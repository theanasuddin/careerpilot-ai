"""One scheduler run. Supabase Cron calls POST /internal/tick every minute.

Each run follows the watchlist and queues what's due: boards to fetch, the daily rounds of
everyone whose hour it is, a look for those with a new job that fits very well, and the demo's
new day. Then it works through queued tasks, reads what new ads ask for and brings everyone's
scores up to date, until its time budget is spent. Whatever is left waits for the next minute.
"""

import logging
import time
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from typing import Any

import httpx
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from landswell.core.config import Settings, get_settings
from landswell.db.repositories import write_setting
from landswell.demo import DEMO_PERSON, ahead
from landswell.demo.stage import DEMO_DAY, queue_demo_day, set_the_stage
from landswell.demo.visitors import clear_out
from landswell.documents.service import READ_CV, read_in_background
from landswell.emails.closing import CLOSING_NOTE, put_closing, queue_closing
from landswell.emails.interview import INTERVIEW_NOTE, put_interviews, queue_interviews
from landswell.emails.outbox import SEND_EMAIL, prune_emails, send_stored
from landswell.emails.owner import OWNER_REPORT, put_report, queue_report
from landswell.emails.week import WEEK_NOTE, put_week, queue_weeks
from landswell.emails.welcome import put_welcomes
from landswell.interviews import store as interviews
from landswell.jobs.cleanup import close_unread_jobs, delete_old_jobs
from landswell.jobs.reading import ENGLISH_AD, read_ads, write_english
from landswell.jobs.refresh import (
    FETCH_BOARD,
    enqueue_due_fetches,
    fetch_company,
    sync_watchlist,
)
from landswell.llm import own
from landswell.llm.catalog import Catalog
from landswell.llm.openrouter import OutOfReach
from landswell.matching.upkeep import keep_scores_fresh, meet
from landswell.scout.alert import ALERT_LOOK, look, queue_alerts
from landswell.scout.round import DAILY_ROUND, make_it_again, make_round, queue_rounds
from landswell.sources.base import make_client
from landswell.tasks.errors import TaskError
from landswell.tasks.queue import expire_abandoned, lease_next, mark_done, mark_failed, prune
from landswell.tasks.trouble import LAST_TICK

log = logging.getLogger(__name__)

# Supabase Cron gives up waiting after 55 seconds. Start nothing new after this.
BUDGET_SECONDS = 40.0


@dataclass(frozen=True)
class Context:
    session: AsyncSession
    # For work that needs more than one, or none while it waits for a model.
    sessions: async_sessionmaker[AsyncSession]
    client: httpx.AsyncClient
    settings: Settings
    # The first one is 1.
    attempt: int


Handler = Callable[[Context, dict[str, Any]], Awaitable[object]]


async def _fetch_board(context: Context, payload: dict[str, Any]) -> object:
    return await fetch_company(context.session, context.client, int(payload["company_id"]))


async def _read_cv(context: Context, payload: dict[str, Any]) -> object:
    return await read_in_background(context.session, context.settings, payload)


async def _english_ad(context: Context, payload: dict[str, Any]) -> object:
    return await write_english(context.session, context.settings, int(payload["job_id"]))


async def _daily_round(context: Context, payload: dict[str, Any]) -> object:
    user_id = uuid.UUID(payload["user_id"])
    # The first one comes right after they've said what they look for.
    await meet(context.session, context.settings, user_id)
    return await make_round(
        context.sessions,
        context.settings,
        user_id,
        date.fromisoformat(payload["day"]),
        attempt=context.attempt,
    )


async def _alert_look(context: Context, payload: dict[str, Any]) -> object:
    return await look(
        context.sessions, context.settings, uuid.UUID(payload["user_id"]), attempt=context.attempt
    )


async def _closing_note(context: Context, payload: dict[str, Any]) -> object:
    who, day = uuid.UUID(payload["user_id"]), date.fromisoformat(payload["day"])
    return await put_closing(context.session, context.settings, who, day)


async def _interview_note(context: Context, payload: dict[str, Any]) -> object:
    who, day = uuid.UUID(payload["user_id"]), date.fromisoformat(payload["day"])
    return await put_interviews(context.session, context.settings, who, day)


async def _week_note(context: Context, payload: dict[str, Any]) -> object:
    who, day = uuid.UUID(payload["user_id"]), date.fromisoformat(payload["day"])
    return await put_week(context.session, context.settings, who, day)


async def _keep_up_models(context: Context, payload: dict[str, Any]) -> object:
    try:
        models = await Catalog(context.settings).models()
    except OutOfReach as exc:
        raise TaskError(f"No list of models from OpenRouter: {exc}", retryable=True) from exc
    return await own.keep_up(context.session, models)


async def _owner_report(context: Context, payload: dict[str, Any]) -> object:
    return await put_report(context.session)


async def _demo_day(context: Context, payload: dict[str, Any]) -> object:
    day = date.fromisoformat(payload["day"])
    await set_the_stage(context.session, day)
    # In the middle of the day it's a new version of the story, and she'd pick from that.
    await make_it_again(context.session, DEMO_PERSON, day)
    return await ahead.begin(context.session)


async def _demo_ahead(context: Context, payload: dict[str, Any]) -> object:
    return await ahead.take_turn(context.sessions, context.settings, ahead.Turn.of(payload))


async def _prepare_interview(context: Context, payload: dict[str, Any]) -> object:
    who = uuid.UUID(payload["application_id"])
    return await interviews.get_ready_behind(context.session, context.settings, who)


async def _send_email(context: Context, payload: dict[str, Any]) -> object:
    return await send_stored(context.session, context.settings, uuid.UUID(payload["email_id"]))


HANDLERS: dict[str, Handler] = {
    FETCH_BOARD: _fetch_board,
    READ_CV: _read_cv,
    ENGLISH_AD: _english_ad,
    DAILY_ROUND: _daily_round,
    ALERT_LOOK: _alert_look,
    CLOSING_NOTE: _closing_note,
    INTERVIEW_NOTE: _interview_note,
    WEEK_NOTE: _week_note,
    OWNER_REPORT: _owner_report,
    own.KEEP_UP: _keep_up_models,
    interviews.PREPARE: _prepare_interview,
    SEND_EMAIL: _send_email,
    DEMO_DAY: _demo_day,
    ahead.DEMO_AHEAD: _demo_ahead,
}


@dataclass
class TickSummary:
    watchlist_changed: bool = False
    queued: int = 0
    rounds: int = 0
    alerts: int = 0
    # Notes about jobs that close, interviews and the week, and welcomes.
    notes: int = 0
    done: int = 0
    failed: int = 0
    retrying: int = 0
    pruned: int = 0
    jobs_closed: int = 0
    jobs_deleted: int = 0
    ads_read: int = 0
    ads_embedded: int = 0
    people_scored: int = 0
    seconds: float = 0.0
    errors: list[str] = field(default_factory=list)


async def run_tick(
    sessionmaker: async_sessionmaker[AsyncSession],
    *,
    settings: Settings | None = None,
    budget_seconds: float = BUDGET_SECONDS,
    client_factory: Callable[[], httpx.AsyncClient] = make_client,
) -> TickSummary:
    settings = settings or get_settings()
    started = time.monotonic()
    summary = TickSummary()
    async with sessionmaker() as session:
        summary.watchlist_changed = await sync_watchlist(session)
        summary.queued = await enqueue_due_fetches(session)
        summary.rounds = await queue_rounds(session, emails=settings.can_email)
        if settings.can_email:
            summary.alerts = await queue_alerts(session)
            summary.notes = await queue_closing(session) + await queue_interviews(session)
            summary.notes += await queue_weeks(session) + await put_welcomes(session, settings)
            if settings.owner_email:
                await queue_report(session)
        await own.queue_keeping_up(session)
        if settings.has_demo:
            await queue_demo_day(session)
            await clear_out(session)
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
                        raise TaskError(f"No handler for {task.kind}.", retryable=False)
                    context = Context(session, sessionmaker, client, settings, task.attempts)
                    await handler(context, task.payload)
                except TaskError as exc:
                    await session.rollback()
                    await mark_failed(
                        session, task, str(exc), retryable=exc.retryable, retry_at=exc.retry_at
                    )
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

        # At least one round every minute, so a long queue of boards can't hold this up.
        while read := await read_ads(session):
            await session.commit()
            summary.ads_read += read
            if time.monotonic() - started >= budget_seconds:
                break

        upkeep = await keep_scores_fresh(
            session, settings, lambda: time.monotonic() - started < budget_seconds
        )
        summary.ads_embedded = upkeep.ads_embedded
        summary.people_scored = upkeep.people_scored

        summary.pruned = await prune(session) + await prune_emails(session)
        summary.jobs_closed = await close_unread_jobs(session)
        summary.jobs_deleted = await delete_old_jobs(session)
        # Whoever watches from outside can see that it got through to the end.
        await write_setting(session, LAST_TICK, datetime.now(UTC).isoformat())
        await session.commit()
    summary.seconds = round(time.monotonic() - started, 2)
    return summary
