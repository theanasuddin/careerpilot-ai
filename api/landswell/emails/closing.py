"""The evening before a job on someone's board closes: what's done for it, and what isn't.

One email a day at most, with every job that closes on the next one. Whoever saved the job a few
hours ago has just read when it closes, and gets none.
"""

import uuid
from collections.abc import Sequence
from datetime import UTC, date, datetime, timedelta

from sqlalchemy import Date, cast, exists, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from landswell.core.config import Settings
from landswell.cv import store as cvs
from landswell.cv.store import CvStanding
from landswell.db.models import Application, Job, JobRequirements, Preferences, Profile
from landswell.emails.outbox import put
from landswell.emails.page import Lead, Link, Page
from landswell.emails.parts import coming_up, job_card, named, small_links, the_ad
from landswell.jobs.search import JobRow, Viewer, read_viewer
from landswell.letters import store as letters
from landswell.letters.store import Standing
from landswell.tasks.queue import enqueue

CLOSING_NOTE = "closing_note"
# After work, while there's an evening left to finish it.
FROM, UNTIL = 17, 22
SAVED_BEFORE = timedelta(hours=6)
MOST = 3


async def queue_closing(session: AsyncSession, now: datetime | None = None) -> int:
    """A note for everyone with a saved job that closes tomorrow, once it's evening there."""
    now = now or datetime.now(UTC)
    local = func.timezone(Preferences.timezone, now)
    hour, today = func.extract("hour", local), cast(local, Date)
    one_closes = exists().where(
        Application.user_id == Preferences.user_id,
        Application.stage == "saved",
        Application.moved_at < now - SAVED_BEFORE,
        Job.id == Application.job_id,
        Job.closed_at.is_(None),
        JobRequirements.job_id == Job.id,
        JobRequirements.closes_on == today + 1,
    )
    due = await session.execute(
        select(Preferences.user_id, today)
        .join(Profile, Profile.user_id == Preferences.user_id)
        .where(
            Preferences.closing_enabled,
            Profile.email.is_not(None),
            hour >= FROM,
            hour < UNTIL,
            one_closes,
        )
    )
    queued = 0
    for user_id, day in due.all():
        payload = {"user_id": str(user_id), "day": day.isoformat()}
        key = f"{CLOSING_NOTE}:{user_id}:{day}"
        queued += await enqueue(session, CLOSING_NOTE, payload, idempotency_key=key)
    return queued


async def put_closing(
    session: AsyncSession, settings: Settings, user_id: uuid.UUID, day: date
) -> uuid.UUID | None:
    """Leave the email for the scheduler to send. None when nothing closes any more. Commits."""
    viewer = await read_viewer(session, user_id)
    tomorrow = day + timedelta(days=1)
    due = await coming_up(session, user_id, tomorrow, steps=timedelta(), closing=timedelta())
    rows = [each.row for each in due if each.step is None and each.on == tomorrow]
    if not rows:
        return None
    page = _page(
        settings,
        viewer,
        rows,
        day,
        letters_for=await letters.standings(session, user_id),
        cvs_for=await cvs.standings(session, user_id),
        wants=await session.get_one(Preferences, user_id),
    )
    key = f"closing:{user_id}:{day}"
    email_id = await put(session, page, kind="closing", key=key, user_id=user_id)
    await session.commit()
    return email_id


def _page(
    settings: Settings,
    viewer: Viewer,
    rows: Sequence[JobRow],
    today: date,
    *,
    letters_for: dict[uuid.UUID, Standing],
    cvs_for: dict[uuid.UUID, CvStanding],
    wants: Preferences,
) -> Page:
    count, web = len(rows), settings.web_url
    more = f", and {count - 1} more" if count > 1 else ""
    these = "this job and haven't" if count == 1 else f"these {count} jobs and haven't"
    blocks: list[Lead] = []
    for row in rows[:MOST]:
        assert row.application is not None
        its = row.application.id
        done = what_is_done(letters_for.get(its), cvs_for.get(its))
        ready = all(is_done for _, is_done in done)
        go_on = Link(
            "Send your application" if ready else "Finish the application",
            f"{web}/applications/{its}",
        )
        card = job_card(row, viewer, today, web, None)
        blocks.append(Lead(card, done=done, buttons=(go_on, *the_ad(row.job))))
    return Page(
        subject=f"Closes tomorrow: {named(rows[0].job)}{more}",
        preview=". ".join(said for said, _ in blocks[0].done) + ".",
        heading="Tomorrow is the last day",
        date=f"{today:%A %-d %B}",
        summary=f"You saved {these} applied yet."
        + (" The others that close are on your board." if count > MOST else ""),
        blocks=tuple(blocks),
        small_print="You get one of these the evening before a job on your board closes.",
        small_links=small_links(settings, wants),
    )


def what_is_done(letter: Standing | None, cv: CvStanding | None) -> tuple[tuple[str, bool], ...]:
    """Without any changes for the job, the CV is the profile, and there's nothing to say."""
    said = {
        None: ("There's no letter yet", False),
        "writing": ("A letter is being written", False),
        "draft": ("Your letter needs a last look", False),
        "approved": ("Your letter is ready", True),
    }[letter.state if letter else None]
    if cv is None or cv.state == "writing":
        return (said,)
    if cv.state == "ready":
        return said, ("Your CV for this job is ready", True)
    return said, ("There are suggestions for your CV to look at", False)
