"""The daily email: today's picks with a reason for each, and what's coming up.

It's written when the round is stored, and only when there's something to say: a job, a step
that's due today, or a last day to apply that's getting close.
"""

import uuid
from collections.abc import Sequence
from dataclasses import replace
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from landswell.agent.answer import JobNote
from landswell.agent.jobs import read_jobs
from landswell.core.config import Settings
from landswell.db.models import Preferences, Profile
from landswell.emails.outbox import put
from landswell.emails.page import Block, Buttons, JobCard, Jobs, Lead, Link, Page
from landswell.emails.parts import (
    Due,
    coming_up,
    first_name,
    job_card,
    named,
    next_steps,
    reminders,
    small_links,
    the_ad,
)
from landswell.jobs.search import JobRow, Viewer

# How early we say that a job on their board closes, and on which of those days it's worth an
# email of its own. The day before has one (closing.py), unless they've switched that off.
CLOSING_SOON, WORTH_AN_EMAIL, THE_DAY_BEFORE = timedelta(days=3), (0, 3), 1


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
    if not says_something:
        return None
    return replace(page, summary=text, preview=f"{page.preview} {text}".strip())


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
    user_id, web = viewer.user_id, settings.web_url
    due = await coming_up(session, user_id, today, steps=timedelta(days=1), closing=CLOSING_SOON)
    profile = await session.get_one(Profile, user_id)
    wants = await session.get_one(Preferences, user_id)
    by_job = {note.job_id: note for note in notes}
    rows = [
        row
        for row in await read_jobs(session, viewer, by_job)
        if not (row.feedback and row.feedback.verdict == "bad")
    ]
    subject = _subject(rows, due, today, wants)
    page = Page(
        subject=subject or "Your emails from Landswell arrive",
        preview=" ".join(f"Today: {each.step}." for each in due if each.step and each.on == today),
        heading=f"Hi, {name}" if (name := first_name(profile)) else "Today",
        date=f"{today:%A %-d %B}",
        summary="",
        blocks=(
            *_picks(rows, viewer, by_job, today, web, chat_id),
            reminders(due, today, web),
            await next_steps(session, user_id, web),
        ),
        small_print=(
            f"You get this at {wants.digest_hour}:00 on days when there's something to say."
        ),
        small_links=small_links(settings, wants),
    )
    return page, subject is not None


def _picks(
    rows: Sequence[JobRow],
    viewer: Viewer,
    notes: dict[int, JobNote],
    today: date,
    web: str,
    chat_id: uuid.UUID | None,
) -> list[Block]:
    """The first one with all there is to say, and the others below it."""
    if not rows:
        return []
    # When all of them are new, the summary says so.
    mixed = not all(notes[row.job.id].new for row in rows)
    cards = [job_card(row, viewer, today, web, notes[row.job.id], mark=mixed) for row in rows]
    first, *others = cards
    see = Link("See the job", first.url)
    blocks: list[Block] = [Lead(first, _label(cards), buttons=(see, *the_ad(rows[0].job)))]
    if others:
        blocks.append(Jobs(tuple(others), "Also worth a look"))
    if chat_id:
        ask = "Ask about these jobs" if others else "Ask about this job"
        blocks.append(Buttons((Link(ask, f"{web}/agent/{chat_id}"),), quiet=True))
    return blocks


def _label(cards: Sequence[JobCard]) -> str:
    """New jobs come first, so an older one may fit better."""
    if len(cards) == 1:
        return "Today's pick"
    best = max(int(card.fit[0]) if card.fit else 0 for card in cards)
    first = cards[0]
    return "Best match today" if first.fit and int(first.fit[0]) == best else "New today"


def _worth_an_email(due: Due, today: date, wants: Preferences) -> bool:
    if due.step:
        return due.on == today
    left = (due.on - today).days
    return left in WORTH_AN_EMAIL or (left == THE_DAY_BEFORE and not wants.closing_enabled)


def _subject(
    picked: Sequence[JobRow], due: Sequence[Due], today: date, wants: Preferences
) -> str | None:
    """None when nothing in it is worth an email."""
    if picked:
        others = len(picked) - 1
        return named(picked[0].job) + (f", and {others} more" if others else "")
    first = next((each for each in due if _worth_an_email(each, today, wants)), None)
    if first is None:
        return None
    if first.step:
        # "Today: Technical interview, 13:00, Kaarnavene Labs"
        return f"Today: {first.step}" + (
            f", {first.row.job.company_name}" if first.interview else ""
        )
    left = (first.on - today).days
    when = {0: "Last day to apply", 1: "Apply by tomorrow"}.get(left, f"{left} days left to apply")
    return f"{when}: {named(first.row.job)}"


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
