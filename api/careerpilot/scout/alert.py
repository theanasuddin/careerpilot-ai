"""An email right away when a job comes in that fits very well, for those who want one.

The scores find it, and the question of the daily round decides whether it's worth someone's
time. There's only an email: the job is on top of their best matches already.
"""

import uuid
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import ColumnElement, Text, cast, func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from careerpilot.agent.desk import open_desk
from careerpilot.agent.steps import Steps
from careerpilot.core.config import Settings
from careerpilot.db.models import Email, Job, Match, Preferences, Profile, ScoutedJob, Task
from careerpilot.emails.alert import write_alert
from careerpilot.emails.outbox import put
from careerpilot.llm.router import Model
from careerpilot.scout.candidates import JUST_LISTED, shortlist
from careerpilot.scout.round import DAILY_ROUND, had_a_round, read_and_pick, remember
from careerpilot.tasks.queue import enqueue

ALERT_LOOK = "alert_look"
# Nobody wants these at night. What comes in then can wait for the morning.
FROM, UNTIL = 8, 21
APART = timedelta(hours=4)
# What came in before that was there for the last daily round.
LATELY = timedelta(days=1)
# With the daily rounds, before the boards.
PRIORITY = 5


async def queue_alerts(session: AsyncSession, now: datetime | None = None) -> int:
    """A look at what's new for everyone with a score that's high enough, once an hour at
    most."""
    now = now or datetime.now(UTC)
    hour = func.extract("hour", func.timezone(Preferences.timezone, now))
    due = await session.scalars(
        select(Preferences.user_id)
        .join(Profile, Profile.user_id == Preferences.user_id)
        .where(
            Preferences.alerts_enabled,
            Profile.email.is_not(None),
            hour >= FROM,
            hour < UNTIL,
            _something_new(now),
            ~_had_one(now),
            # The first email someone gets is the one with the jobs of the day.
            had_a_round(),
            ~_round_to_come(),
        )
        .order_by(Preferences.user_id)
    )
    queued = 0
    for user_id in due.all():
        queued += await enqueue(
            session,
            ALERT_LOOK,
            {"user_id": str(user_id)},
            idempotency_key=f"{ALERT_LOOK}:{user_id}:{now:%Y-%m-%dT%H}",
            priority=PRIORITY,
        )
    return queued


def _something_new(now: datetime) -> ColumnElement[bool]:
    """A rough look, because it runs every minute. `shortlist` knows the rest."""
    looked_at = (
        select(ScoutedJob.job_id)
        .where(ScoutedJob.job_id == Job.id, ScoutedJob.user_id == Preferences.user_id)
        .correlate(Job, Preferences)
    )
    return (
        select(Match.job_id)
        .join(Job, Job.id == Match.job_id)
        .where(
            Match.user_id == Preferences.user_id,
            Match.score >= Preferences.alert_threshold,
            Job.first_seen_at >= now - LATELY,
            Job.listed_at >= now - JUST_LISTED,
            Job.closed_at.is_(None),
            ~looked_at.exists(),
        )
        .correlate(Preferences)
        .exists()
    )


def _had_one(now: datetime) -> ColumnElement[bool]:
    return (
        select(Email.id)
        .where(
            Email.user_id == Preferences.user_id,
            Email.kind == "alert",
            Email.created_at > now - APART,
        )
        .exists()
    )


def _round_to_come() -> ColumnElement[bool]:
    """Today's round is waiting for a model. It gets to pick first."""
    return (
        select(Task.id)
        .where(
            Task.kind == DAILY_ROUND,
            Task.status.in_(("queued", "running")),
            Task.payload["user_id"].astext == cast(Preferences.user_id, Text),
        )
        .exists()
    )


async def look(
    sessions: async_sessionmaker[AsyncSession],
    settings: Settings,
    user_id: uuid.UUID,
    *,
    attempt: int = 1,
    now: datetime | None = None,
    models: tuple[Model, ...] | None = None,
) -> uuid.UUID | None:
    """Returns the email it left for the scheduler, or None when nothing is worth one. Raises
    TaskError while it's worth waiting for a model."""
    now = now or datetime.now(UTC)
    async with sessions() as session:
        wants = await session.get(Preferences, user_id)
        # A model may have kept us waiting until the evening.
        if wants is None or not (wants.alerts_enabled and _is_daytime(wants, now)):
            return None
        if await session.scalar(select(_had_one(now)).where(Preferences.user_id == user_id)):
            return None
        at_least = wants.alert_threshold
    desk = await open_desk(sessions, settings, user_id, Steps())
    if desk.viewer.matcher is None:
        return None
    async with sessions() as session:
        found = await shortlist(session, user_id, since=now - LATELY, at_least=at_least)
    if not found.ids:
        return None
    picked = await read_and_pick(desk, found, attempt, models)
    async with sessions() as session:
        await remember(session, user_id, found.ids, {note.job_id for note in picked.notes})
        email_id = None
        if page := await write_alert(session, settings, desk.viewer, picked.notes):
            key = f"alert:{user_id}:{picked.notes[0].job_id}"
            email_id = await put(session, page, kind="alert", key=key, user_id=user_id)
        await session.commit()
    return email_id


def _is_daytime(wants: Preferences, now: datetime) -> bool:
    return FROM <= now.astimezone(ZoneInfo(wants.timezone)).hour < UNTIL
