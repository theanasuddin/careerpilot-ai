"""Keeping jobs fresh: following the watchlist, and reading each board when it's due."""

import logging
from datetime import UTC, datetime
from typing import cast

import httpx
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from careerpilot.db.models import Company
from careerpilot.db.repositories import read_setting, write_setting
from careerpilot.jobs.ingest import IngestResult, ingest_board
from careerpilot.jobs.watchlist import WATCHLIST, WatchedCompany, watchlist_hash
from careerpilot.sources.base import Ats, Board, Region, SourceError
from careerpilot.sources.registry import source_for

log = logging.getLogger(__name__)

FETCH_BOARD = "fetch_board"


def board_of(company: Company) -> Board:
    # The table's check constraints keep both values to the known ones.
    return Board(cast(Ats, company.ats), company.board_token, cast(Region, company.region))


async def sync_watchlist(
    session: AsyncSession, entries: tuple[WatchedCompany, ...] | None = None
) -> bool:
    """Make the companies table match the watchlist in code. Returns whether it changed."""
    entries = WATCHLIST if entries is None else entries
    digest = watchlist_hash(entries)
    if await read_setting(session, "watchlist_hash") == digest:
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
    await write_setting(session, "watchlist_hash", digest)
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
