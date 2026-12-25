"""On Friday afternoon: what someone's week brought, what's still open and what the next week has.

It comes before the weekend, when people who have a job write their applications, and it isn't on
the same day as another email in the morning. Rules write all of it.
"""

import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import Date, and_, cast, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from landswell.agent.answer import JobNote
from landswell.agent.jobs import read_jobs
from landswell.core.config import Settings
from landswell.db.models import (
    AgentRun,
    Application,
    ApplicationEvent,
    Job,
    Preferences,
    Profile,
)
from landswell.emails.outbox import put
from landswell.emails.page import Buttons, Jobs, Link, Numbers, Page
from landswell.emails.parts import (
    coming_up,
    first_name,
    job_card,
    next_steps,
    reminders,
    small_links,
)
from landswell.jobs.listing import Lists, Search
from landswell.jobs.search import JobRow, Viewer, read_viewer, with_details
from landswell.tasks.queue import enqueue

WEEK_NOTE = "week_note"
# The way Postgres counts them, from Monday on.
FRIDAY = 5
FROM, UNTIL = 16, 21
WEEK = timedelta(days=7)
# Whoever hasn't had the app open for so long has moved on, and we stop.
GONE = timedelta(days=28)
MOST_JOBS = 3


@dataclass(frozen=True)
class Week:
    # Jobs that came in and fit well.
    new: int
    sent: int
    # Employers who said something: an interview, an offer or a no.
    answers: int
    # Applications that nobody has answered.
    waiting: int
    # What we picked for them, and how much of that they could still apply for.
    picked: int
    open: tuple[tuple[JobRow, JobNote], ...]


async def queue_weeks(session: AsyncSession, now: datetime | None = None) -> int:
    """A note for everyone where it's Friday afternoon."""
    now = now or datetime.now(UTC)
    local = func.timezone(Preferences.timezone, now)
    hour = func.extract("hour", local)
    due = await session.execute(
        select(Preferences.user_id, cast(local, Date))
        .join(Profile, Profile.user_id == Preferences.user_id)
        .where(
            Preferences.weekly_enabled,
            Profile.email.is_not(None),
            Profile.last_seen_at >= now - GONE,
            func.extract("isodow", local) == FRIDAY,
            hour >= FROM,
            hour < UNTIL,
        )
    )
    queued = 0
    for user_id, day in due.all():
        payload = {"user_id": str(user_id), "day": day.isoformat()}
        key = f"{WEEK_NOTE}:{user_id}:{day}"
        queued += await enqueue(session, WEEK_NOTE, payload, idempotency_key=key)
    return queued


async def put_week(
    session: AsyncSession, settings: Settings, user_id: uuid.UUID, day: date
) -> uuid.UUID | None:
    """Leave the email for the scheduler to send, if there's something to say. Commits."""
    viewer = await read_viewer(session, user_id)
    page = await write_week(session, settings, viewer, day)
    if page is None:
        return None
    email_id = await put(session, page, kind="week", key=f"week:{user_id}:{day}", user_id=user_id)
    await session.commit()
    return email_id


async def write_week(
    session: AsyncSession, settings: Settings, viewer: Viewer, today: date
) -> Page | None:
    user_id, web = viewer.user_id, settings.web_url
    wants = await session.get_one(Preferences, user_id)
    profile = await session.get_one(Profile, user_id)
    week = await read_week(session, viewer, today, ZoneInfo(wants.timezone))
    due = await coming_up(session, user_id, today, steps=WEEK, closing=WEEK)
    left = await next_steps(session, user_id, web)
    if not (week.sent or week.answers or week.open or due or left.items):
        return None
    name = first_name(profile)
    still_open = [job_card(row, viewer, today, web, note) for row, note in week.open[:MOST_JOBS]]
    return Page(
        subject=_subject(week),
        preview=in_a_sentence(week),
        heading=f"Your week, {name}" if name else "Your week",
        date=f"{today:%A %-d %B}",
        summary=in_a_sentence(week),
        blocks=(
            _numbers(week),
            Jobs(tuple(still_open), "Picked for you, and still open"),
            reminders(due, today, web),
            left,
            Buttons((Link("Open your board", f"{web}/applications"),)),
        ),
        small_print=f"You get this on Fridays at {FROM}:00, when there's something to say.",
        small_links=small_links(settings, wants),
    )


async def read_week(session: AsyncSession, viewer: Viewer, today: date, zone: ZoneInfo) -> Week:
    """The seven days until today, which is one of them."""
    user_id, first = viewer.user_id, today - WEEK + timedelta(days=1)
    since = datetime.combine(first, datetime.min.time(), zone)
    found = await Lists(session, viewer).find(Search(fit=["strong"]), new_since=since)
    new = await session.scalar(
        with_details(select(func.count()), user_id).select_from(Job).where(*found.conditions)
    )
    # A job that went back to Saved keeps the day someone applied, in case they undo that.
    sent = await session.scalar(
        select(func.count()).where(
            Application.user_id == user_id,
            Application.stage != "saved",
            Application.applied_on.between(first, today),
        )
    )
    said_something = or_(
        ApplicationEvent.stage.in_(("interview", "offer")),
        and_(ApplicationEvent.stage == "closed", ApplicationEvent.outcome == "rejected"),
    )
    answers = await session.scalar(
        select(func.count(ApplicationEvent.application_id.distinct()))
        .join(Application, Application.id == ApplicationEvent.application_id)
        .where(
            Application.user_id == user_id,
            # Whoever moves one back to where it was before an answer corrects a slip.
            Application.stage.in_(("interview", "offer", "closed")),
            ApplicationEvent.at >= since,
            said_something,
        )
    )
    waiting = await session.scalar(
        select(func.count()).where(Application.user_id == user_id, Application.stage == "applied")
    )
    picked = await _picked_since(session, user_id, since)
    return Week(
        new=new or 0,
        sent=sent or 0,
        answers=answers or 0,
        waiting=waiting or 0,
        picked=len(picked),
        open=await _still_open(session, viewer, picked, today),
    )


async def _picked_since(
    session: AsyncSession, user_id: uuid.UUID, since: datetime
) -> dict[int, JobNote]:
    answers = await session.scalars(
        select(AgentRun.answer)
        .where(
            AgentRun.user_id == user_id,
            AgentRun.scheduled,
            AgentRun.created_at >= since,
            AgentRun.answer.is_not(None),
        )
        .order_by(AgentRun.created_at)
    )
    return {
        note["job_id"]: JobNote(**note) for answer in answers if answer for note in answer["jobs"]
    }


async def _still_open(
    session: AsyncSession, viewer: Viewer, picked: dict[int, JobNote], today: date
) -> tuple[tuple[JobRow, JobNote], ...]:
    """Those they haven't done anything with, the best first."""

    def is_open(row: JobRow) -> bool:
        closes = row.found.closes_on if row.found else None
        return not (row.application or row.job.closed_at or (closes and closes < today)) and not (
            row.feedback and row.feedback.verdict == "bad"
        )

    rows = [row for row in await read_jobs(session, viewer, picked) if is_open(row)]
    rows.sort(key=lambda row: fit.total if (fit := viewer.fit(row)) else 0, reverse=True)
    return tuple((row, picked[row.job.id]) for row in rows)


def _numbers(week: Week) -> Numbers:
    """Without those that are nothing. Nobody needs to read that they've sent 0 applications."""
    all_of_them = (
        (week.new, "new job that fits you well", "new jobs that fit you well"),
        (week.sent, "application sent", "applications sent"),
        (week.answers, "answer", "answers"),
        (week.waiting, "waiting for an answer", "waiting for an answer"),
    )
    return Numbers(
        tuple(
            (f"{number}", one if number == 1 else many)
            for number, one, many in all_of_them
            if number
        )
    )


def _subject(week: Week) -> str:
    said = [f"{_count(week.sent, 'application')} sent"] if week.sent else []
    if week.answers:
        said.append(_count(week.answers, "answer"))
    if said:
        return f"Your week: {', '.join(said)}"
    if week.open:
        return f"Your week: {_count(len(week.open), 'good job')} still open"
    return "Your week, and what's next"


def in_a_sentence(week: Week) -> str:
    applied = f"You sent {_count(week.sent, 'application')}"
    heard = f"{_count(week.answers, 'employer')} answered"
    if week.sent and week.answers:
        return f"{applied}, and {heard}."
    if week.sent:
        return f"{applied} this week."
    if week.answers:
        return f"{heard[0].upper()}{heard[1:]} you this week."
    if week.open:
        some = f"{len(week.open)} of them {'is' if len(week.open) == 1 else 'are'} still open"
        return f"We picked {_count(week.picked, 'job')} for you this week, and {some}."
    return "A quiet week. This is what's next."


def _count(number: int, what: str) -> str:
    return f"{number} {what}" if number == 1 else f"{number} {what}s"
