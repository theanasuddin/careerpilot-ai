"""One scheduler run. Supabase Cron calls POST /internal/tick every minute.

Each run follows the watchlist, queues the boards that are due and then works through
queued tasks until its time budget is spent. Whatever is left waits for the next minute.
"""

import logging
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any

import httpx
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from careerpilot.jobs.refresh import (
    FETCH_BOARD,
    enqueue_due_fetches,
    fetch_company,
    sync_watchlist,
)
from careerpilot.sources.base import SourceError, make_client
from careerpilot.tasks.queue import expire_abandoned, lease_next, mark_done, mark_failed, prune

log = logging.getLogger(__name__)

# Supabase Cron gives up waiting after 55 seconds. Start nothing new after this.
BUDGET_SECONDS = 40.0

Handler = Callable[[AsyncSession, httpx.AsyncClient, dict[str, Any]], Awaitable[object]]


async def _fetch_board(
    session: AsyncSession, client: httpx.AsyncClient, payload: dict[str, Any]
) -> object:
    return await fetch_company(session, client, int(payload["company_id"]))


HANDLERS: dict[str, Handler] = {FETCH_BOARD: _fetch_board}


@dataclass
class TickSummary:
    watchlist_changed: bool = False
    queued: int = 0
    done: int = 0
    failed: int = 0
    retrying: int = 0
    pruned: int = 0
    seconds: float = 0.0
    errors: list[str] = field(default_factory=list)


async def run_tick(
    sessionmaker: async_sessionmaker[AsyncSession],
    *,
    budget_seconds: float = BUDGET_SECONDS,
    client_factory: Callable[[], httpx.AsyncClient] = make_client,
) -> TickSummary:
    started = time.monotonic()
    summary = TickSummary()
    async with sessionmaker() as session:
        summary.watchlist_changed = await sync_watchlist(session)
        summary.queued = await enqueue_due_fetches(session)
        await expire_abandoned(session)
        await session.commit()

        async with client_factory() as client:
            while time.monotonic() - started < budget_seconds:
                task = await lease_next(session)
                await session.commit()
                if task is None:
                    break
                handler = HANDLERS.get(task.kind)
                try:
                    if handler is None:
                        raise SourceError(f"No handler for {task.kind}.", retryable=False)
                    await handler(session, client, task.payload)
                except SourceError as exc:
                    await session.rollback()
                    await mark_failed(session, task, str(exc), retryable=exc.retryable)
                    retrying = exc.retryable and task.attempts_left
                    summary.retrying += retrying
                    summary.failed += not retrying
                    summary.errors.append(f"{task.kind} {task.payload}: {exc}")
                except Exception as exc:
                    log.exception("Task %s (%s) failed", task.id, task.kind)
                    await session.rollback()
                    error = f"{type(exc).__name__}: {exc}"
                    await mark_failed(session, task, error, retryable=True)
                    summary.retrying += task.attempts_left
                    summary.failed += not task.attempts_left
                    summary.errors.append(f"{task.kind} {task.payload}: {error}")
                else:
                    await mark_done(session, task.id)
                    summary.done += 1
                await session.commit()

        summary.pruned = await prune(session)
        await session.commit()
    summary.seconds = round(time.monotonic() - started, 2)
    return summary
