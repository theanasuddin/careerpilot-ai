from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta

import pytest
from fastapi import FastAPI
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from careerpilot.db.models import Company, Job, JobPosting
from careerpilot.jobs.ingest import ingest_board
from tests.jobs_helpers import AD, add_company, posting

pytestmark = [pytest.mark.db, pytest.mark.usefixtures("db")]

NOW = datetime(2026, 12, 21, 12, 0, tzinfo=UTC)


@pytest.fixture
async def session(app: FastAPI) -> AsyncIterator[AsyncSession]:
    async with app.state.sessionmaker() as session:
        yield session


async def open_jobs(session: AsyncSession) -> list[Job]:
    rows = await session.scalars(select(Job).where(Job.closed_at.is_(None)).order_by(Job.id))
    return list(rows)


async def test_new_postings_become_jobs(session: AsyncSession) -> None:
    company = await add_company(session)

    result = await ingest_board(
        session,
        company,
        [posting("1"), posting("2", title="Product Designer", description_html="<p>Figma</p>")],
        now=NOW,
    )
    await session.commit()

    assert (result.created, result.merged, result.skipped) == (2, 0, 0)
    jobs = await open_jobs(session)
    assert [job.title for job in jobs] == ["Data Engineer", "Product Designer"]
    first = jobs[0]
    assert first.company_name == "Wolt"
    assert first.countries == ["FI"]
    assert first.cities == ["Helsinki"]
    assert first.location_scope == "europe"
    assert first.language == "en"
    assert first.listed_at == datetime(2026, 12, 1, tzinfo=UTC)
    assert first.description_text.startswith("You will design")
    assert company.open_jobs == 2
    assert company.last_success_at == NOW


async def test_jobs_only_outside_europe_and_open_applications_are_skipped(
    session: AsyncSession,
) -> None:
    company = await add_company(session)

    result = await ingest_board(
        session,
        company,
        [
            posting("1", locations=["Remote, United States"], work_mode="remote"),
            posting("2", title="Open application"),
            posting("3", locations=["Remote"], work_mode="remote"),
        ],
        now=NOW,
    )

    assert result.skipped == 2
    jobs = await open_jobs(session)
    assert [(job.title, job.location_scope) for job in jobs] == [("Data Engineer", "global")]


async def test_an_imported_job_is_kept_even_outside_europe(session: AsyncSession) -> None:
    company = await add_company(session)

    await ingest_board(
        session,
        company,
        [posting("7", locations=["Austin, TX"])],
        keep_keys=frozenset({"7"}),
        now=NOW,
    )

    jobs = await open_jobs(session)
    assert [(job.countries, job.location_scope) for job in jobs] == [(["US"], "outside")]


async def test_the_same_ad_in_two_cities_is_one_job(session: AsyncSession) -> None:
    company = await add_company(session)
    stockholm_ad = AD.replace("delivery network", "delivery network in Stockholm")

    result = await ingest_board(
        session,
        company,
        [
            posting("1"),
            posting("2", locations=["Stockholm, Sweden"]),
            posting("3", locations=["Berlin"], description_html=stockholm_ad),
        ],
        now=NOW,
    )

    assert (result.created, result.merged) == (1, 2)
    jobs = await open_jobs(session)
    assert len(jobs) == 1
    assert jobs[0].countries == ["FI", "SE", "DE"]
    assert jobs[0].location_text == "Helsinki, Finland; Stockholm, Sweden; Berlin"
    postings = await session.scalar(select(func.count()).select_from(JobPosting))
    assert postings == 3


async def test_same_title_with_a_different_ad_stays_separate(session: AsyncSession) -> None:
    company = await add_company(session)

    await ingest_board(
        session,
        company,
        [posting("1"), posting("2", description_html="<p>Payments team, Scala and Spark.</p>")],
        now=NOW,
    )

    assert len(await open_jobs(session)) == 2


async def test_refresh_updates_changes_and_closes_what_is_gone(session: AsyncSession) -> None:
    company = await add_company(session)
    await ingest_board(session, company, [posting("1"), posting("2", title="Analyst")], now=NOW)
    await session.commit()

    later = NOW + timedelta(hours=4)
    result = await ingest_board(
        session, company, [posting("1", title="Senior Data Engineer")], now=later
    )
    await session.commit()

    assert (result.updated, result.closed) == (1, 1)
    jobs = list(await session.scalars(select(Job).order_by(Job.id)))
    assert jobs[0].title == "Senior Data Engineer"
    assert jobs[0].last_seen_at == later
    assert jobs[1].closed_at == later
    assert company.open_jobs == 1


async def test_unchanged_postings_only_get_seen(session: AsyncSession) -> None:
    company = await add_company(session)
    await ingest_board(session, company, [posting("1")], now=NOW)

    result = await ingest_board(session, company, [posting("1")], now=NOW + timedelta(hours=4))

    assert (result.created, result.updated, result.closed) == (0, 0, 0)


async def test_a_job_back_within_two_days_keeps_its_place(session: AsyncSession) -> None:
    company = await add_company(session)
    await ingest_board(session, company, [posting("1")], now=NOW)
    await ingest_board(session, company, [], now=NOW + timedelta(hours=4))
    assert await open_jobs(session) == []

    await ingest_board(session, company, [posting("1")], now=NOW + timedelta(hours=8))

    jobs = await open_jobs(session)
    assert jobs[0].listed_at == datetime(2026, 12, 1, tzinfo=UTC)


async def test_a_job_back_after_a_long_gap_is_listed_as_new(session: AsyncSession) -> None:
    company = await add_company(session)
    await ingest_board(session, company, [posting("1")], now=NOW)
    await ingest_board(session, company, [], now=NOW + timedelta(hours=4))

    back = NOW + timedelta(days=5)
    await ingest_board(session, company, [posting("1")], now=back)

    jobs = await open_jobs(session)
    assert jobs[0].listed_at == back


async def test_a_posting_seen_on_two_company_rows_does_not_clash(session: AsyncSession) -> None:
    # Greenhouse IDs are global, so one posting can turn up on two boards we follow.
    first = await add_company(session, "relex")
    second = await add_company(session, "relex-eu", region="eu")
    await ingest_board(session, first, [posting("1")], now=NOW)

    await ingest_board(session, second, [posting("1")], now=NOW)
    await session.commit()

    assert len(await open_jobs(session)) == 1
    refreshed = await session.get(Company, second.id)
    assert refreshed is not None


async def test_only_web_links_are_kept(session: AsyncSession) -> None:
    company = await add_company(session)

    result = await ingest_board(
        session,
        company,
        [
            posting("1", url="javascript:alert(1)"),
            posting("2", apply_url="javascript:alert(1)", title="Analyst"),
        ],
        now=NOW,
    )

    assert result.skipped == 1
    jobs = await open_jobs(session)
    assert [(job.title, job.apply_url) for job in jobs] == [("Analyst", None)]
