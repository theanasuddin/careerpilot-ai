"""Keeping jobs fresh: following the watchlist, queueing board fetches, importing a link."""

import hashlib
import logging
import re
from datetime import UTC, datetime
from typing import cast

import httpx
from sqlalchemy import select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from careerpilot.db.models import Company, InternalSetting, JobPosting
from careerpilot.jobs.ingest import IngestResult, ingest_board
from careerpilot.jobs.watchlist import (
    WATCHLIST,
    WatchedCompany,
    teamtailor_hosts,
    watchlist_hash,
)
from careerpilot.sources.base import Ats, Board, NormalizedJob, Region, SourceError
from careerpilot.sources.registry import source_for
from careerpilot.sources.urls import JobLink, job_key, parse_job_url

log = logging.getLogger(__name__)

FETCH_BOARD = "fetch_board"


def board_of(company: Company) -> Board:
    # The table's check constraints keep both values to the known ones.
    return Board(cast(Ats, company.ats), company.board_token, cast(Region, company.region))


async def _setting(session: AsyncSession, key: str) -> str | None:
    return await session.scalar(select(InternalSetting.value).where(InternalSetting.key == key))


async def _set_setting(session: AsyncSession, key: str, value: str) -> None:
    await session.execute(
        insert(InternalSetting)
        .values(key=key, value=value)
        .on_conflict_do_update(
            index_elements=["key"], set_={"value": value, "updated_at": text("now()")}
        )
    )


async def sync_watchlist(
    session: AsyncSession, entries: tuple[WatchedCompany, ...] | None = None
) -> bool:
    """Make the companies table match the watchlist in code. Returns whether it changed."""
    entries = WATCHLIST if entries is None else entries
    digest = watchlist_hash(entries)
    if await _setting(session, "watchlist_hash") == digest:
        return False
    existing = list(await session.scalars(select(Company)))
    by_board = {(c.ats, c.board_token): c for c in existing}
    by_slug = {c.slug: c for c in existing}
    listed: set[int] = set()
    for entry in entries:
        company = by_board.get((entry.ats, entry.token)) or by_slug.get(entry.slug)
        if company is None:
            company = Company(slug=entry.slug, ats=entry.ats, board_token=entry.token)
            session.add(company)
        moved = (company.ats, company.board_token, company.region) != (
            entry.ats,
            entry.token,
            entry.region,
        )
        company.slug = entry.slug
        company.name = entry.name
        company.ats = entry.ats
        company.board_token = entry.token
        company.region = entry.region
        if moved and company.id is not None:
            # The employer moved to another board: read the new one on the next tick.
            company.next_fetch_at = datetime.now(UTC)
            company.last_error = None
        company.country = entry.country
        company.website = entry.website
        company.on_watchlist = True
        await session.flush()
        listed.add(company.id)
    for company in existing:
        if company.id not in listed:
            company.on_watchlist = False
    await _set_setting(session, "watchlist_hash", digest)
    return True


async def enqueue_due_fetches(session: AsyncSession, limit: int = 100) -> int:
    """Queue a fetch for every company whose board is due, and schedule its next one."""
    result = await session.execute(
        text(
            """
            with due as (
                select id, next_fetch_at
                from app.companies
                where next_fetch_at <= now()
                order by next_fetch_at
                limit :limit
                for update skip locked
            ), queued as (
                insert into app.tasks (kind, payload, idempotency_key)
                select :kind,
                       jsonb_build_object('company_id', id),
                       :kind || ':' || id || ':' || floor(extract(epoch from next_fetch_at))::bigint
                from due
                on conflict (idempotency_key) do nothing
                returning id
            )
            update app.companies c
            set next_fetch_at = now()
                    + make_interval(mins => c.fetch_interval_minutes) * (0.9 + random() * 0.2),
                updated_at = now()
            from due
            where c.id = due.id
            returning c.id
            """
        ),
        {"limit": limit, "kind": FETCH_BOARD},
    )
    return len(result.all())


async def fetch_company(
    session: AsyncSession, client: httpx.AsyncClient, company_id: int
) -> IngestResult | None:
    """Read one company's board and store what it lists. Errors go on the company too."""
    company = await session.get(Company, company_id)
    if company is None:
        return None
    board = board_of(company)
    try:
        jobs = await source_for(board.ats).fetch(client, board)
    except SourceError as exc:
        company.last_fetched_at = datetime.now(UTC)
        company.last_error = str(exc)
        await session.commit()
        raise
    result = await ingest_board(session, company, jobs)
    await session.commit()
    log.info("Fetched %s: %s", company.slug, result)
    return result


class LinkImportError(Exception):
    """A pasted link we can't import. The message is shown to people."""

    def __init__(self, message: str, *, status: int = 422) -> None:
        super().__init__(message)
        self.status = status


def _slug_for(board: Board) -> str:
    """greenhouse-wolt, or teamtailor-career-eficode-com-1a2b3c when the token had to change."""
    token = re.sub(r"[^a-z0-9]+", "-", board.token.lower()).strip("-")
    if token != board.token.lower():
        token = f"{token}-{hashlib.sha256(board.token.encode()).hexdigest()[:6]}"
    return f"{board.ats}-{token}"


def _company_name(board: Board, jobs: list[NormalizedJob]) -> str:
    for job in jobs:
        if job.company_name:
            return job.company_name
    words = re.split(r"[^A-Za-z0-9]+", board.token.split(".")[0])
    return " ".join(word.capitalize() for word in words if word) or board.token


async def import_job_link(session: AsyncSession, client: httpx.AsyncClient, url: str) -> int:
    """Store the job behind a pasted link, plus the rest of its board. Returns the job ID."""
    link: JobLink | None = parse_job_url(url, teamtailor_hosts())
    if link is None:
        raise LinkImportError(
            "We can read links to jobs on Greenhouse, Lever, Ashby, Recruitee and Teamtailor. "
            "Pasting the text of other ads comes with CV upload."
        )
    board = link.board
    company = await session.scalar(
        select(Company).where(Company.ats == board.ats, Company.board_token == board.token)
    )
    if company is not None:
        board = board_of(company)
    try:
        jobs = await source_for(board.ats).fetch(client, board)
    except SourceError as exc:
        if exc.retryable:
            raise LinkImportError(f"{exc} Try again in a few minutes.", status=502) from exc
        raise LinkImportError(str(exc)) from exc
    wanted = next((job for job in jobs if job_key(job) == link.key), None)
    if wanted is None:
        raise LinkImportError(
            "That job isn't on the employer's board any more. It may have been filled.",
            status=404,
        )
    if company is None:
        # Two people can import from the same new board at once; the second insert is a no-op.
        await session.execute(
            insert(Company)
            .values(
                slug=_slug_for(board),
                name=_company_name(board, jobs),
                ats=board.ats,
                board_token=board.token,
                region=board.region,
                on_watchlist=False,
            )
            .on_conflict_do_nothing()
        )
        company = await session.scalar(
            select(Company).where(Company.ats == board.ats, Company.board_token == board.token)
        )
        if company is None:  # pragma: no cover - the insert or a concurrent one made it
            raise LinkImportError("We couldn't store that job. Try again.", status=500)
    await ingest_board(session, company, jobs, keep_keys=frozenset({link.key}))
    job_id = await session.scalar(
        select(JobPosting.job_id).where(
            JobPosting.source == wanted.source, JobPosting.external_id == wanted.external_id
        )
    )
    await session.commit()
    if job_id is None:  # pragma: no cover - ingest stores every kept job
        raise LinkImportError("We couldn't store that job. Try again.", status=500)
    return job_id
