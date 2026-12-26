"""The evening before an interview: when and where it is, who's there, what to take along, what to
get across, and what to ask them.

One email an evening, with everything that's tomorrow. What to prepare is only in there when it's
all for one employer. Otherwise each has a button to its own page.
"""

import uuid
from collections.abc import Sequence
from datetime import UTC, date, datetime, timedelta
from urllib.parse import quote_plus

from sqlalchemy import Date, cast, exists, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from landswell.attachments.advice import called
from landswell.attachments.kinds import label
from landswell.core.config import Settings
from landswell.cv.rules import listing
from landswell.db.models import Application, Interview, Preferences, Profile
from landswell.emails.outbox import put
from landswell.emails.page import Block, Buttons, Item, JobCard, Lead, Link, Listing, Page
from landswell.emails.parts import Due, coming_up, small_links
from landswell.interviews import store
from landswell.interviews.day import points_of
from landswell.interviews.planned import DUE, clock, ends_at, is_a_link, place_label
from landswell.interviews.store import Preparation
from landswell.letters.text import as_people_say
from landswell.llm.plain import tidy_line
from landswell.tasks.queue import enqueue

INTERVIEW_NOTE = "interview_note"
# After work, while there's an evening left to get ready.
FROM, UNTIL = 17, 22
# Whoever has just written it down knows when it is.
ADDED_BEFORE = timedelta(hours=1)


async def queue_interviews(session: AsyncSession, now: datetime | None = None) -> int:
    """A note for everyone with an interview tomorrow, once it's evening there."""
    now = now or datetime.now(UTC)
    local = func.timezone(Preferences.timezone, now)
    hour, today = func.extract("hour", local), cast(local, Date)
    one_is_tomorrow = exists().where(
        Application.user_id == Preferences.user_id,
        Application.stage != "closed",
        Interview.application_id == Application.id,
        Interview.held_on == today + 1,
        Interview.created_at < now - ADDED_BEFORE,
    )
    due = await session.execute(
        select(Preferences.user_id, today)
        .join(Profile, Profile.user_id == Preferences.user_id)
        .where(
            Preferences.interview_enabled,
            Profile.email.is_not(None),
            hour >= FROM,
            hour < UNTIL,
            one_is_tomorrow,
        )
    )
    queued = 0
    for user_id, day in due.all():
        payload = {"user_id": str(user_id), "day": day.isoformat()}
        key = f"{INTERVIEW_NOTE}:{user_id}:{day}"
        queued += await enqueue(session, INTERVIEW_NOTE, payload, idempotency_key=key)
    return queued


async def put_interviews(
    session: AsyncSession, settings: Settings, user_id: uuid.UUID, day: date
) -> uuid.UUID | None:
    """Leave the email for the scheduler to send. None when nothing is tomorrow any more.
    Commits."""
    tomorrow = day + timedelta(days=1)
    due = await coming_up(session, user_id, tomorrow, steps=timedelta(), closing=timedelta())
    talks = [each for each in due if each.interview and each.on == tomorrow]
    if not talks:
        return None
    applications = {_application(each).id for each in talks}
    found = None
    if len(applications) == 1:
        found = await _what_helps(session, settings, applications.pop())
    wants = await session.get_one(Preferences, user_id)
    page = _page(settings, talks, found, day, wants)
    key = f"interview:{user_id}:{day}"
    email_id = await put(session, page, kind="interview", key=key, user_id=user_id)
    await session.commit()
    return email_id


async def _what_helps(
    session: AsyncSession, settings: Settings, application_id: uuid.UUID
) -> Preparation:
    """Whoever hasn't looked at the page yet gets what the rules have."""
    application = await session.get_one(Application, application_id, with_for_update=True)
    found = await store.read(session, application)
    if found.status == "none":
        await store.prepare(session, settings, application, with_model=False)
        found = await store.read(session, application)
    return found


def _application(due: Due) -> Application:
    assert due.row.application is not None
    return due.row.application


def _page(
    settings: Settings,
    talks: Sequence[Due],
    found: Preparation | None,
    today: date,
    wants: Preferences,
) -> Page:
    first, *others = talks
    interview, employer = _interview(first), as_people_say(first.row.job.company_name)
    is_due = interview.kind in DUE
    helps = [] if found is None or is_due else _to_have_at_hand(found, _page_of(first, settings))
    at = f" at {clock(interview.starts_at)}" if interview.starts_at else ""
    what = f"{interview.name}{' for ' if is_due else ' at '}{employer}"
    more = f", and {len(others)} more" if others else ""
    if others:
        things = "things" if any(_interview(each).kind in DUE for each in talks) else "interviews"
        heading, summary = f"You have {len(talks)} {things} tomorrow", ""
        if found is None:
            summary = "Each of them has a page of its own."
    else:
        heading = "It's due tomorrow" if is_due else "Your interview is tomorrow"
        summary = "" if is_due else "Here's what to get across, and what to ask them."
    return Page(
        subject=f"{'Due tomorrow' if is_due else 'Tomorrow'}{at}: {what}{more}",
        preview=_where_and_who(interview) or f"For {tidy_line(first.row.job.title, 90)}.",
        heading=heading,
        date=f"{today:%A %-d %B}",
        summary=summary,
        blocks=(*(_lead(each, settings) for each in talks), *helps),
        small_print="You get one of these the evening before an interview.",
        small_links=small_links(settings, wants),
    )


def _interview(due: Due) -> Interview:
    assert due.interview is not None
    return due.interview


def _page_of(due: Due, settings: Settings) -> str:
    return f"{settings.web_url}/applications/{_application(due).id}/interview"


def _lead(due: Due, settings: Settings) -> Lead:
    job, interview = due.row.job, _interview(due)
    page = _page_of(due, settings)
    card = JobCard(
        title=interview.name,
        url=page,
        where=f"{tidy_line(job.title, 90)} at {as_people_say(job.company_name)}",
        fit=None,
        note=_where_and_who(interview),
        facts=" ".join((interview.notes or "").split()),
    )
    buttons = [Link("Open your preparation", page)]
    if place := interview.place:
        if is_a_link(place):
            buttons.append(Link(f"Open {place_label(place)}", place))
        elif interview.kind == "on_site":
            buttons.append(Link("Show it on a map", map_url(place)))
    return Lead(card, label=_time_label(interview), buttons=tuple(buttons))


def map_url(place: str) -> str:
    return f"https://www.google.com/maps/search/?api=1&query={quote_plus(place)}"


def _time_label(interview: Interview) -> str:
    """ "Tomorrow, 13:00 to 14:00" """
    if interview.starts_at is None:
        return "Due tomorrow" if interview.kind in DUE else "Tomorrow"
    begins = clock(interview.starts_at)
    if interview.kind in DUE:
        return f"Due tomorrow, {begins}"
    until = f" to {clock(ends_at(interview).time())}" if interview.minutes else ""
    return f"Tomorrow, {begins}{until}"


def _where_and_who(interview: Interview) -> str:
    """ "On Microsoft Teams, with Petra Salo (Team Lead) and Jari Koski." """
    place, people = interview.place or "", [_with_role(each) for each in interview.people]
    where = {"video": "A video call", "phone": "A phone call"}.get(interview.kind or "", "")
    if place:
        where = f"On {place_label(place)}" if is_a_link(place) else place
    who = f"with {listing(people)}" if people else ""
    said = ", ".join(filter(None, [where, who]))
    return f"{said[:1].upper()}{said[1:]}." if said else ""


def _with_role(person: str) -> str:
    """ "Petra Salo, Team Lead" the way it stands in a sentence."""
    name, _, role = person.partition(", ")
    return f"{name} ({role})" if role else name


def _to_have_at_hand(found: Preparation, page: str) -> list[Block]:
    blocks: list[Block] = []
    if found.along is not None:
        along = ("Your letter and your CV", *(label(called(paper)) for paper in found.along))
        blocks.append(Listing("What to take along", tuple(Item(each, about="") for each in along)))
        blocks.append(Buttons((Link("Print all of it", page),), quiet=True))
    points = [Item(point.text, about=point.where or "") for point in points_of(found)]
    blocks.append(Listing("What to get across", tuple(points)))
    if gap := found.sides.grounds.gap:
        about = " or ".join(gap.names)
        blocks.append(Listing(f"If they ask about {about}", (Item(gap.said, about=""),)))
    asks = [Item(row.question, about="") for row in found.for_them if row.chosen]
    return [*blocks, Listing("What to ask them", tuple(asks))]
