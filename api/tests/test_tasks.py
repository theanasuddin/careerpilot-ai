from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta

import httpx
import pytest
import respx
from fastapi import FastAPI
from sqlalchemy import select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from careerpilot.db.models import Company, Job, Task
from careerpilot.jobs import refresh
from careerpilot.jobs.watchlist import WatchedCompany
from careerpilot.tasks.queue import (
    enqueue,
    expire_abandoned,
    lease_next,
    mark_done,
    mark_failed,
    prune,
    retry_delay,
)
from tests.matching_helpers import EMBEDDINGS, vectors_reply
from tests.sources_fixtures import ashby_job, greenhouse_job

pytestmark = [pytest.mark.db, pytest.mark.usefixtures("db")]

WATCHLIST = (
    WatchedCompany("wolt", "Wolt", "greenhouse", "wolt", "FI", "https://wolt.com"),
    WatchedCompany("supercell", "Supercell", "ashby", "supercell", "FI", "https://supercell.com"),
)


@pytest.fixture
async def session(app: FastAPI) -> AsyncIterator[AsyncSession]:
    async with app.state.sessionmaker() as session:
        yield session


async def test_enqueue_is_idempotent(session: AsyncSession) -> None:
    assert await enqueue(session, "fetch_board", {"company_id": 1}, idempotency_key="a")
    assert not await enqueue(session, "fetch_board", {"company_id": 1}, idempotency_key="a")
    await session.commit()

    tasks = list(await session.scalars(select(Task)))
    assert len(tasks) == 1


async def test_two_workers_never_lease_the_same_task(app: FastAPI) -> None:
    async with app.state.sessionmaker() as setup:
        await enqueue(setup, "fetch_board", {"n": 1}, idempotency_key="one")
        await enqueue(setup, "fetch_board", {"n": 2}, idempotency_key="two")
        await setup.commit()

    async with app.state.sessionmaker() as first, app.state.sessionmaker() as second:
        a = await lease_next(first)
        b = await lease_next(second)
        c = await lease_next(second)
        await first.commit()
        await second.commit()

    assert a is not None and b is not None
    assert {a.payload["n"], b.payload["n"]} == {1, 2}
    assert c is None
    assert a.attempts == 1


async def test_failures_back_off_then_give_up(session: AsyncSession) -> None:
    await enqueue(session, "fetch_board", {}, idempotency_key="x")
    now = datetime.now(UTC)

    task = await lease_next(session, now)
    assert task is not None
    await mark_failed(session, task, "Greenhouse asked us to slow down.", retryable=True, now=now)
    stored = await session.scalar(select(Task))
    assert stored is not None
    assert (stored.status, stored.run_after) == ("queued", now + timedelta(minutes=2))
    assert await lease_next(session, now) is None

    task = await lease_next(session, now + timedelta(minutes=3))
    assert task is not None and task.attempts == 2
    await mark_failed(session, task, "No such board.", retryable=False, now=now)
    await session.refresh(stored)
    assert (stored.status, stored.last_error) == ("failed", "No such board.")


def test_retry_delay_grows_and_is_capped() -> None:
    assert [retry_delay(n) for n in (1, 2, 3)] == [
        timedelta(minutes=2),
        timedelta(minutes=8),
        timedelta(minutes=32),
    ]
    assert retry_delay(9) == timedelta(hours=2)


async def test_abandoned_tasks_are_retried_then_failed(session: AsyncSession) -> None:
    await enqueue(session, "fetch_board", {}, idempotency_key="x")
    now = datetime.now(UTC)
    for attempt in range(4):
        task = await lease_next(session, now + timedelta(minutes=10 * attempt))
        assert task is not None
    assert await lease_next(session, now + timedelta(hours=1)) is None

    assert await expire_abandoned(session, now + timedelta(hours=1)) == 1
    stored = await session.scalar(select(Task))
    assert stored is not None and stored.status == "failed"


async def test_finished_tasks_are_pruned_after_a_week(session: AsyncSession) -> None:
    await enqueue(session, "fetch_board", {}, idempotency_key="old")
    await enqueue(session, "fetch_board", {}, idempotency_key="new")
    old = await session.scalar(select(Task).where(Task.idempotency_key == "old"))
    new = await session.scalar(select(Task).where(Task.idempotency_key == "new"))
    assert old is not None and new is not None
    now = datetime.now(UTC)
    await mark_done(session, old.id, now - timedelta(days=8))
    await mark_done(session, new.id, now)

    assert await prune(session, now) == 1


async def tick_secret(session: AsyncSession) -> str:
    value = await session.scalar(
        text("select value from app.internal_settings where key = 'tick_secret'")
    )
    assert isinstance(value, str) and len(value) == 64
    return value


async def test_tick_needs_the_secret(client: httpx.AsyncClient, session: AsyncSession) -> None:
    missing = await client.post("/internal/tick")
    wrong = await client.post("/internal/tick", headers={"X-Tick-Secret": "nope"})

    assert missing.status_code == 403
    assert wrong.status_code == 403
    assert wrong.json()["error"]["code"] == "forbidden"


@respx.mock
async def test_tick_follows_the_watchlist_and_fetches_due_boards(
    client: httpx.AsyncClient, session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(refresh, "WATCHLIST", WATCHLIST)
    respx.get("https://boards-api.greenhouse.io/v1/boards/wolt/jobs?content=true").respond(
        json={"jobs": [greenhouse_job(1), greenhouse_job(2, title="Analyst")]}
    )
    respx.get("https://api.ashbyhq.com/posting-api/job-board/supercell").respond(status_code=503)
    respx.post(url__startswith=EMBEDDINGS).mock(side_effect=vectors_reply)
    headers = {"X-Tick-Secret": await tick_secret(session)}

    first = await client.post("/internal/tick", headers=headers)
    second = await client.post("/internal/tick", headers=headers)

    assert first.status_code == 200
    summary = first.json()
    assert summary["watchlist_changed"] is True
    assert (summary["queued"], summary["done"], summary["retrying"]) == (2, 1, 1)
    # Two ads for each of the two embedding models, and nobody to score them for yet.
    assert (summary["ads_read"], summary["ads_embedded"], summary["people_scored"]) == (2, 4, 0)
    supercell_id = await session.scalar(select(Company.id).where(Company.slug == "supercell"))
    assert summary["errors"] == [
        f"fetch_board {{'company_id': {supercell_id}}}: "
        "Ashby had a problem on its side (status 503)."
    ]
    assert second.json()["watchlist_changed"] is False
    assert second.json()["queued"] == 0

    companies = {c.slug: c for c in await session.scalars(select(Company))}
    assert companies["wolt"].open_jobs == 2
    assert companies["wolt"].next_fetch_at > datetime.now(UTC) + timedelta(hours=3)
    assert companies["supercell"].last_error == "Ashby had a problem on its side (status 503)."
    jobs = list(await session.scalars(select(Job)))
    assert len(jobs) == 2


@respx.mock
async def test_watchlist_changes_reach_the_companies_table(
    session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    await refresh.sync_watchlist(session, WATCHLIST)
    renamed = (
        WatchedCompany("wolt", "Wolt Enterprises", "greenhouse", "wolt", "FI", "https://wolt.com"),
    )

    assert await refresh.sync_watchlist(session, renamed)
    await session.commit()

    companies = {c.slug: c for c in await session.scalars(select(Company))}
    assert companies["wolt"].name == "Wolt Enterprises"
    assert companies["supercell"].on_watchlist is False


@respx.mock
async def test_a_due_company_is_queued_once(session: AsyncSession) -> None:
    await refresh.sync_watchlist(session, WATCHLIST)
    await session.execute(
        update(Company).values(next_fetch_at=datetime.now(UTC) - timedelta(minutes=1))
    )

    assert await refresh.enqueue_due_fetches(session) == 2
    assert await refresh.enqueue_due_fetches(session) == 0


@respx.mock
async def test_fetching_a_company_records_success(session: AsyncSession) -> None:
    await refresh.sync_watchlist(session, WATCHLIST)
    supercell = await session.scalar(select(Company).where(Company.slug == "supercell"))
    assert supercell is not None
    respx.get("https://api.ashbyhq.com/posting-api/job-board/supercell").respond(
        json={"jobs": [ashby_job()]}
    )

    async with httpx.AsyncClient() as http:
        result = await refresh.fetch_company(session, http, supercell.id)

    assert result is not None and result.created == 1
    await session.refresh(supercell)
    assert supercell.open_jobs == 1 and supercell.last_error is None
