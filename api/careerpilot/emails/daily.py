"""The daily email: today's picks with a reason for each, and what's coming up.

It's written when the round is stored, and only when there's something to say: a job, a step
that's due today, or a last day to apply that's getting close.
"""

import uuid
from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from careerpilot.agent.answer import JobNote
from careerpilot.agent.jobs import listed_label, place_label, read_jobs
from careerpilot.agent.stages import day_label
from careerpilot.applications.nudges import Nudge, find_nudges
from careerpilot.core.config import Settings
from careerpilot.db.models import Application, Job, JobRequirements, Preferences, Profile
from careerpilot.emails.outbox import off_url, put
from careerpilot.emails.page import Item, JobCard, Link, Listing, Page
from careerpilot.jobs.search import JobRow, Viewer, select_jobs
from careerpilot.llm.plain import tidy_line
from careerpilot.matching.words import strength

MOST_REMINDERS = 5
# How early we say that a job on their board closes, and on which of those days it's worth an
# email of its own.
CLOSING_SOON, WORTH_AN_EMAIL = timedelta(days=3), (0, 1, 3)


@dataclass(frozen=True)
class Due:
    """Something with a date on the person's board."""

    row: JobRow
    on: date
    # What they planned, or None for the last day to apply.
    step: str | None


async def coming_up(session: AsyncSession, user_id: uuid.UUID, today: date) -> list[Due]:
    """Steps for today and tomorrow, those they've missed, and saved jobs that close soon."""
    planned = Application.next_on <= today + timedelta(days=1)
    closing = and_(
        Application.stage == "saved",
        Job.closed_at.is_(None),
        JobRequirements.closes_on.between(today, today + CLOSING_SOON),
    )
    rows = await session.execute(
        select_jobs(user_id).where(Application.stage != "closed", or_(planned, closing))
    )
    found: list[Due] = []
    for each in rows:
        row = JobRow(*each)
        application, ad = row.application, row.found
        assert application is not None
        if application.next_on and application.next_on <= today + timedelta(days=1):
            found.append(Due(row, application.next_on, application.next_step))
        if (
            application.stage == "saved"
            and not row.job.closed_at
            and ad
            and ad.closes_on
            and today <= ad.closes_on <= today + CLOSING_SOON
        ):
            found.append(Due(row, ad.closes_on, None))
    return sorted(found, key=lambda due: (due.on, due.row.job.id))


async def write_daily(
    session: AsyncSession,
    settings: Settings,
    viewer: Viewer,
    today: date,
    *,
    text: str,
    notes: Sequence[JobNote],
    chat_id: uuid.UUID,
) -> Page | None:
    """None when there's nothing to say today."""
    page, says_something = await _write(session, settings, viewer, today, notes, chat_id)
    return (
        replace(page, summary=text, preview=f"{page.preview} {text}".strip())
        if (says_something)
        else None
    )


async def write_sample(
    session: AsyncSession,
    settings: Settings,
    viewer: Viewer,
    *,
    notes: Sequence[JobNote],
    chat_id: uuid.UUID | None,
) -> Page:
    """For someone who wants to see one now, whether there's something to say or not."""
    wants = await session.get_one(Preferences, viewer.user_id)
    today = datetime.now(ZoneInfo(wants.timezone)).date()
    page, says_something = await _write(session, settings, viewer, today, notes, chat_id)
    text = (
        "This is what your daily email looks like."
        if says_something
        else "Your emails arrive. There's nothing new for you right now, and on a day like this "
        "you wouldn't get one."
    )
    return replace(
        page,
        summary=text,
        preview=text,
        small_print=(
            "You asked for this one in your settings. The daily one comes at "
            f"{wants.digest_hour}:00 on days when there's something to say."
        ),
    )


async def _write(
    session: AsyncSession,
    settings: Settings,
    viewer: Viewer,
    today: date,
    notes: Sequence[JobNote],
    chat_id: uuid.UUID | None,
) -> tuple[Page, bool]:
    """The email without its summary, and whether there's anything in it that's worth one."""
    due = await coming_up(session, viewer.user_id, today)
    profile = await session.get_one(Profile, viewer.user_id)
    wants = await session.get_one(Preferences, viewer.user_id)
    web = settings.web_url
    by_job = {note.job_id: note for note in notes}
    rows = [
        row
        for row in await read_jobs(session, viewer, by_job)
        if not (row.feedback and row.feedback.verdict == "bad")
    ]
    subject = _subject([row.job for row in rows], due, today)
    # When all of them are new, the summary says so.
    mixed = not all(by_job[row.job.id].new for row in rows)
    page = Page(
        subject=subject or "Your emails from CareerPilot arrive",
        preview=" ".join(f"Today: {each.step}." for each in due if each.step and each.on == today),
        heading=f"Hi, {name}" if (name := first_name(profile)) else "Today",
        date=f"{today:%A %-d %B}",
        summary="",
        jobs=tuple(
            job_card(row, viewer, by_job[row.job.id], today, web, mark=mixed) for row in rows
        ),
        button=Link("Ask about these jobs", f"{web}/agent/{chat_id}") if rows else None,
        lists=(
            Listing(
                "Coming up", tuple(_reminder(each, today, web) for each in due[:MOST_REMINDERS])
            ),
            Listing(
                "Next steps",
                tuple(_step(each, web) for each in await find_nudges(session, viewer.user_id)),
            ),
        ),
        small_print=(
            f"You get this at {wants.digest_hour}:00 on days when there's something to say."
        ),
        small_links=small_links(settings, wants),
    )
    return page, subject is not None


def first_name(profile: Profile) -> str:
    return (
        (profile.full_name or "").split(maxsplit=1)[0] if (profile.full_name or "").strip() else ""
    )


def small_links(settings: Settings, wants: Preferences) -> tuple[Link, ...]:
    return (
        Link("Change your emails", f"{settings.web_url}/settings#emails"),
        Link("Stop these emails", off_url(settings, wants)),
    )


def job_card(
    row: JobRow, viewer: Viewer, note: JobNote, today: date, web: str, *, mark: bool = False
) -> JobCard:
    """`mark` is whether to say that a job is new."""
    job, fit = row.job, viewer.fit(row)
    place = place_label(job)
    closes = row.found.closes_on if row.found else None
    return JobCard(
        title=tidy_line(job.title, 120),
        url=f"{web}/jobs/{job.id}",
        where=f"{job.company_name}, {place}" if place != "place unknown" else job.company_name,
        fit=(str(fit.total), strength(fit.total).capitalize()) if fit else None,
        note=note.text,
        facts=" ".join(
            filter(None, [listed_label(job), closes and f"Apply by {day_label(closes, today)}."])
        ),
        new=mark and note.new,
    )


def named(job: Job) -> str:
    return f"{tidy_line(job.title, 90)} at {job.company_name}"


def _worth_an_email(due: Due, today: date) -> bool:
    if due.step:
        return due.on == today
    return (due.on - today).days in WORTH_AN_EMAIL


def _subject(picked: Sequence[Job], due: Sequence[Due], today: date) -> str | None:
    """None when nothing in it is worth an email."""
    if picked:
        others = len(picked) - 1
        return named(picked[0]) + (f", and {others} more" if others else "")
    first = next((each for each in due if _worth_an_email(each, today)), None)
    if first is None:
        return None
    if first.step:
        return f"Today: {first.step}"
    left = (first.on - today).days
    when = {0: "Last day to apply", 1: "Apply by tomorrow"}.get(left, f"{left} days left to apply")
    return f"{when}: {named(first.row.job)}"


def _reminder(due: Due, today: date, web: str) -> Item:
    assert due.row.application is not None
    days = (due.on - today).days
    near = {-1: "Yesterday", 0: "Today", 1: "Tomorrow"}
    return Item(
        due.step or "Last day to apply",
        about=f"{tidy_line(due.row.job.title, 90)}, {due.row.job.company_name}",
        url=f"{web}/applications/{due.row.application.id}",
        when=near.get(days, f"{due.on:%a %-d %b}"),
        late=days < 0,
    )


def _step(nudge: Nudge, web: str) -> Item:
    page = f"applications/{nudge.application_id}" if nudge.application_id else "today"
    if nudge.kind in ("plan", "follow_up"):
        page += "#next-step"
    return Item(nudge.title, about=nudge.text, url=f"{web}/{page}")


async def put_daily(
    session: AsyncSession,
    settings: Settings,
    viewer: Viewer,
    today: date,
    *,
    text: str,
    notes: Sequence[JobNote],
    chat_id: uuid.UUID,
) -> uuid.UUID | None:
    """Leave today's email for the scheduler to send, if they want one and there's something
    to say. Returns its ID."""
    if not settings.can_email or not await _wants_it(session, viewer.user_id):
        return None
    page = await write_daily(
        session, settings, viewer, today, text=text, notes=notes, chat_id=chat_id
    )
    if page is None:
        return None
    key = f"daily:{viewer.user_id}:{today}"
    return await put(session, page, kind="daily", key=key, user_id=viewer.user_id)


async def _wants_it(session: AsyncSession, user_id: uuid.UUID) -> bool:
    return bool(
        await session.scalar(
            select(Preferences.user_id)
            .join(Profile, Profile.user_id == Preferences.user_id)
            .where(
                Preferences.user_id == user_id,
                Preferences.digest_enabled,
                Profile.email.is_not(None),
            )
        )
    )
