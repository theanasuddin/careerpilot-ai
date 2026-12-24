"""Which jobs are closed or deleted when nobody else does it, and which stay."""

import uuid
from datetime import UTC, datetime, timedelta

import httpx
import pytest
import respx
from fastapi import FastAPI
from sqlalchemy import func, select, update

from careerpilot.core.config import Settings
from careerpilot.db.models import (
    Application,
    Base,
    Job,
    JobFeedback,
    JobPosting,
    JobRating,
    JobRequirements,
)
from careerpilot.jobs import cleanup
from careerpilot.jobs.cleanup import KEEP_CLOSED, UNREAD, close_unread_jobs, delete_old_jobs
from careerpilot.jobs.ingest import ingest_board
from careerpilot.tasks.tick import run_tick
from tests.agent_helpers import BERLIN, FERRIES, OLD, PIPELINES, SALES, SAUNAS, add_openings
from tests.jobs_helpers import add_company, posting
from tests.matching_helpers import add_person

pytestmark = [pytest.mark.db, pytest.mark.usefixtures("db")]


async def test_old_ads_go_unless_someone_needs_them(app: FastAPI) -> None:
    now = datetime.now(UTC)
    async with app.state.sessionmaker() as session:
        ids = await add_openings(session, BERLIN, FERRIES, OLD, PIPELINES, SALES, SAUNAS)
        person = uuid.uuid4()
        await add_person(session, person)
        # The Berlin one is still open, and this one has only just closed.
        await session.execute(
            update(Job)
            .where(Job.id != ids[BERLIN])
            .values(closed_at=now - KEEP_CLOSED - timedelta(hours=1))
        )
        await session.execute(
            update(Job)
            .where(Job.id == ids[SALES])
            .values(closed_at=now - KEEP_CLOSED + timedelta(hours=1))
        )
        session.add(Application(user_id=person, job_id=ids[FERRIES]))
        session.add(JobRating(user_id=person, job_id=ids[PIPELINES], position=1))
        session.add(JobFeedback(user_id=person, job_id=ids[SAUNAS], verdict="good"))
        await session.commit()

        assert await delete_old_jobs(session, now) == 1
        await session.commit()
        left = set(await session.scalars(select(Job.id)))
        assert left == set(ids.values()) - {ids[OLD]}
        # What hangs on it is gone as well.
        for table in (JobPosting, JobRequirements):
            assert set(await session.scalars(select(table.job_id))) == left
        assert await delete_old_jobs(session, now) == 0


async def test_an_ad_someone_pasted_in_is_theirs(app: FastAPI) -> None:
    async with app.state.sessionmaker() as session:
        ids = await add_openings(session, FERRIES)
        person = uuid.uuid4()
        await add_person(session, person)
        await session.execute(
            update(Job).values(closed_at=datetime.now(UTC) - 2 * KEEP_CLOSED, added_by=person)
        )
        assert await delete_old_jobs(session) == 0
        await session.execute(update(Job).values(added_by=None))
        assert await delete_old_jobs(session) == len(ids)


async def test_jobs_on_a_silent_board_close(app: FastAPI) -> None:
    begun = datetime.now(UTC)
    ads = [posting("1"), posting("2", title="Designer", description_html="<p>Draw maps.</p>")]
    async with app.state.sessionmaker() as session:
        silent = await add_company(session, "silent")
        await ingest_board(session, silent, ads, now=begun)
        read = await add_company(session, "read")
        await ingest_board(session, read, [posting("3")], now=begun + timedelta(days=1))
        await session.commit()

        async def still_open() -> set[str]:
            open_ones = (
                select(JobPosting.external_id)
                .join(Job)
                .where(Job.closed_at.is_(None), JobPosting.closed_at.is_(None))
            )
            return set(await session.scalars(open_ones))

        assert await close_unread_jobs(session, begun + UNREAD) == 0
        late = begun + UNREAD + timedelta(hours=1)
        assert await close_unread_jobs(session, late) == 2
        assert await still_open() == {"3"}
        assert await close_unread_jobs(session, late) == 0
        await session.refresh(silent)
        assert silent.open_jobs == 0

        # The board answers again, with one of them still on it.
        await ingest_board(session, silent, ads[:1], now=late + timedelta(hours=4))
        assert await still_open() == {"1", "3"}
        assert silent.open_jobs == 1


@respx.mock
async def test_the_scheduler_does_it_bit_by_bit(
    app: FastAPI, settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    respx.route().mock(return_value=httpx.Response(404))
    monkeypatch.setattr(cleanup, "AT_ONCE", 1)
    async with app.state.sessionmaker() as session:
        await add_openings(session, FERRIES, SAUNAS)
        await session.execute(update(Job).values(closed_at=datetime.now(UTC) - 2 * KEEP_CLOSED))
        await session.commit()
    for left in (1, 0):
        summary = await run_tick(app.state.sessionmaker, settings=settings, budget_seconds=0)
        assert summary.jobs_deleted == 1
        async with app.state.sessionmaker() as session:
            assert await session.scalar(select(func.count()).select_from(Job)) == left


def test_nothing_else_would_vanish_with_a_job() -> None:
    """Whoever adds a table that points at jobs has to say here what should become of it."""
    pointing = {
        table.name
        for table in Base.metadata.tables.values()
        for key in table.foreign_keys
        if key.column.table.name == "jobs"
    }
    kept_for = {table.__tablename__ for table in cleanup.KEPT_FOR}
    worked_out = {"job_postings", "job_requirements", "job_vectors", "matches"}
    # Words about a match and what the scout has looked at are of no use without the ad.
    assert pointing - kept_for == worked_out | {"match_explanations", "scouted_jobs"}
