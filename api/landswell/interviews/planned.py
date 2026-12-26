"""The interviews of an application: those ahead, and those that are over.

The web app and the agent both go through here. A day and a time are on the person's own clock,
the way an invitation says them.
"""

import re
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from typing import Literal
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from landswell.applications import board
from landswell.db.models import Application, Interview, Preferences

Kind = Literal["video", "phone", "on_site", "recorded", "task"]
KIND_LABELS: dict[Kind, str] = {
    "video": "Video call",
    "phone": "Phone call",
    "on_site": "At their place",
    "recorded": "You record your answers",
    "task": "A task or a test",
}
# Nobody waits at the other end, so the day and the time are when it has to be done.
DUE: tuple[Kind, ...] = ("recorded", "task")
# More rounds than this are rare, and worth a second thought.
MOST = 12
# What a calendar shows when nobody has said how long it takes.
USUALLY = 60
# "Technical interview, 13:00 on Teams", and not "Prepare for the interview".
_IS_ONE = re.compile(
    r"(?!prepar|practi[cs]|rehears|plan|book|read|review|research|check|get|answer|confirm|accept|"
    r"ask|re-?schedul|schedul|arrang|set|choos|pick|find|repl|respond|call|e?-?mail|write|send|"
    r"thank|wait|hear|follow|cancel|declin|move|after|before)(?:[\w-]+ ){0,3}interview\b",
    re.IGNORECASE,
)


class NoSuchInterview(Exception):
    """There's none with this ID, or it's someone else's."""


class TooManyInterviews(Exception):
    """One application has room for MOST."""


@dataclass(frozen=True)
class Details:
    """What an invitation says."""

    name: str
    held_on: date
    kind: Kind | None = None
    starts_at: time | None = None
    minutes: int | None = None
    place: str | None = None
    people: tuple[str, ...] = ()
    notes: str | None = None


# Reading


async def find(
    session: AsyncSession, user_id: uuid.UUID, interview_id: uuid.UUID
) -> tuple[Interview, Application]:
    row = (
        await session.execute(
            select(Interview, Application)
            .join(Application, Application.id == Interview.application_id)
            .where(Interview.id == interview_id, Application.user_id == user_id)
        )
    ).one_or_none()
    if row is None:
        raise NoSuchInterview
    return row[0], row[1]


async def all_of(session: AsyncSession, application_id: uuid.UUID) -> Sequence[Interview]:
    """In the order they're held."""
    return (
        await session.scalars(
            select(Interview)
            .where(Interview.application_id == application_id)
            .order_by(*_IN_ORDER)
            .execution_options(populate_existing=True)
        )
    ).all()


_IN_ORDER = (Interview.held_on, Interview.starts_at.nulls_first(), Interview.id)


async def of_everyone(
    session: AsyncSession, user_id: uuid.UUID
) -> dict[uuid.UUID, list[Interview]]:
    """All of someone's interviews, by application and in the order they're held."""
    rows = await session.scalars(
        select(Interview)
        .join(Application, Application.id == Interview.application_id)
        .where(Application.user_id == user_id)
        .order_by(*_IN_ORDER)
    )
    found: dict[uuid.UUID, list[Interview]] = {}
    for interview in rows:
        found.setdefault(interview.application_id, []).append(interview)
    return found


async def ahead_for(
    session: AsyncSession, user_id: uuid.UUID, now: datetime
) -> dict[uuid.UUID, Interview]:
    """The next interview of each open application that has one, the soonest first."""
    rows = await session.scalars(
        select(Interview)
        .join(Application, Application.id == Interview.application_id)
        .where(Application.user_id == user_id, Application.stage != "closed")
        .order_by(*_IN_ORDER)
    )
    found: dict[uuid.UUID, Interview] = {}
    for interview in rows:
        if not is_over(interview, now):
            found.setdefault(interview.application_id, interview)
    return found


async def now_for(session: AsyncSession, user_id: uuid.UUID) -> datetime:
    """What the person's own clock says."""
    zone = await session.scalar(select(Preferences.timezone).where(Preferences.user_id == user_id))
    return datetime.now(ZoneInfo(zone) if zone else UTC)


def ends_at(interview: Interview) -> datetime:
    """On the person's clock. One without a time takes the whole day."""
    if interview.starts_at is None:
        return datetime.combine(interview.held_on, time(23, 59))
    begins = datetime.combine(interview.held_on, interview.starts_at)
    if interview.kind in DUE:
        return begins
    return begins + timedelta(minutes=interview.minutes or USUALLY)


def is_over(interview: Interview, now: datetime) -> bool:
    return ends_at(interview) < now.replace(tzinfo=None)


def next_of(interviews: Sequence[Interview], now: datetime) -> Interview | None:
    return next((each for each in interviews if not is_over(each, now)), None)


def last_of(interviews: Sequence[Interview], now: datetime) -> Interview | None:
    """The last one that's over."""
    return next((each for each in reversed(interviews) if is_over(each, now)), None)


# Changing


async def add(
    session: AsyncSession,
    application: Application,
    details: Details,
    *,
    today: date,
    by_agent: bool = False,
) -> Interview:
    """An invitation takes the application on to the interviews. The caller commits.
    `application` has to be locked."""
    there = await session.scalar(
        select(func.count()).where(Interview.application_id == application.id)
    )
    if (there or 0) >= MOST:
        raise TooManyInterviews
    interview = Interview(application_id=application.id)
    _fill_in(interview, details)
    session.add(interview)
    await session.flush()
    if application.stage in ("saved", "applied"):
        await board.move(session, application, "interview", today=today, by_agent=by_agent)
    _forget_the_step_for_it(application, details)
    await board.see_if_started(session, application)
    return interview


async def change(session: AsyncSession, interview: Interview, details: Details) -> None:
    _fill_in(interview, details)
    await session.flush()


async def remove(session: AsyncSession, interview: Interview, application: Application) -> None:
    await session.delete(interview)
    await session.flush()
    await board.see_if_started(session, application)


def _fill_in(interview: Interview, details: Details) -> None:
    interview.name, interview.kind = details.name, details.kind
    interview.held_on, interview.starts_at = details.held_on, details.starts_at
    interview.minutes, interview.place = details.minutes, details.place
    interview.people, interview.notes = list(details.people), details.notes


def _forget_the_step_for_it(application: Application, details: Details) -> None:
    """Someone who had it as their next step would see it twice."""
    same_day = application.next_on in (None, details.held_on)
    if same_day and is_one(application.next_step or ""):
        application.next_step = application.next_on = None


def is_one(step: str) -> bool:
    """Whether a next step is the interview itself: "Technical interview at 13:00"."""
    return _IS_ONE.match(step.strip()) is not None


# In words


def clock(at: time) -> str:
    return f"{at:%H:%M}"


def title_of(interview: Interview) -> str:
    """ "Technical interview, 13:00" """
    return ", ".join(
        filter(None, [interview.name, interview.starts_at and clock(interview.starts_at)])
    )


def length_label(minutes: int) -> str:
    """ "an hour", "an hour and a half", "45 minutes", "2 hours" """
    whole, rest = divmod(minutes, 60)
    if rest not in (0, 30) or not whole:
        return "half an hour" if minutes == 30 else f"{minutes} minutes"
    hours = "an hour" if whole == 1 else f"{whole} hours"
    if not rest:
        return hours
    return "an hour and a half" if whole == 1 else f"{whole} and a half hours"


# Where calls are held, by a part of the address.
_CALLS = {
    "teams.": "Microsoft Teams", "meet.google.": "Google Meet", "zoom.": "Zoom",
    "webex.": "Webex", "whereby.": "Whereby", "slack.": "Slack", "skype.": "Skype",
    "hirevue.": "HireVue", "calendly.": "Calendly", "codility.": "Codility",
    "hackerrank.": "HackerRank", "coderpad.": "CoderPad",
}  # fmt: skip


def place_label(place: str) -> str:
    """An address as it is, and "Microsoft Teams" for the long link to a call there."""
    if not is_a_link(place):
        return place
    host = (urlsplit(place).hostname or place).removeprefix("www.")
    return next((name for part, name in _CALLS.items() if part in f"{host}."), host)


def when_label(interview: Interview) -> str:
    """ "Monday 28 December 2026, 13:00 to 14:00" """
    day = f"{interview.held_on:%A %-d %B %Y}"
    if interview.kind in DUE:
        by = f", {clock(interview.starts_at)}" if interview.starts_at else ""
        return f"Due on {day}{by}"
    if interview.starts_at is None:
        return day
    if not interview.minutes:
        return f"{day}, {clock(interview.starts_at)}"
    return f"{day}, {clock(interview.starts_at)} to {clock(ends_at(interview).time())}"


def is_in_person(interview: Interview) -> bool:
    """An invitation with an address and nothing about a call is one to their place."""
    if interview.kind is None:
        return bool(interview.place) and not is_a_link(interview.place)
    return interview.kind == "on_site"


def is_a_link(place: str | None) -> bool:
    return bool(place) and place.lower().startswith(("http://", "https://"))  # type: ignore[union-attr]
