"""What several emails have in them: a job, what's coming up on someone's board, and the links at
the bottom."""

import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, time, timedelta

from sqlalchemy import and_, exists, or_
from sqlalchemy.ext.asyncio import AsyncSession

from landswell.agent.answer import JobNote
from landswell.agent.jobs import listed_label, place_label
from landswell.agent.stages import day_label
from landswell.applications.nudges import Nudge, find_nudges
from landswell.core.config import Settings
from landswell.db.models import (
    Application,
    Interview,
    Job,
    JobRequirements,
    Preferences,
    Profile,
)
from landswell.emails.outbox import off_url
from landswell.emails.page import Item, JobCard, Link, Listing
from landswell.interviews import planned
from landswell.jobs.search import JobRow, Viewer, select_jobs
from landswell.llm.plain import tidy_line
from landswell.matching.words import strength

MOST_REMINDERS = 5


def first_name(profile: Profile) -> str:
    return next(iter((profile.full_name or "").split()), "")


def small_links(settings: Settings, wants: Preferences) -> tuple[Link, ...]:
    return (
        Link("Change your emails", f"{settings.web_url}/settings#emails"),
        Link("Stop these emails", off_url(settings, wants)),
    )


# Jobs


def named(job: Job) -> str:
    return f"{tidy_line(job.title, 90)} at {job.company_name}"


def job_card(
    row: JobRow, viewer: Viewer, today: date, web: str, note: JobNote | None, *, mark: bool = False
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
        note=note.text if note else "",
        facts=" ".join(
            filter(None, [listed_label(job), closes and f"Apply by {day_label(closes, today)}."])
        ),
        new=mark and note is not None and note.new,
    )


def the_ad(job: Job) -> tuple[Link, ...]:
    """Where the employer has it, if that's anywhere. Ads that people paste may have no address."""
    return (Link("Open the ad", job.url),) if job.url.startswith("http") else ()


# What's coming up


@dataclass(frozen=True)
class Due:
    """Something with a date on the person's board."""

    row: JobRow
    on: date
    # What they planned, or None for the last day to apply.
    step: str | None
    interview: Interview | None = None


async def coming_up(
    session: AsyncSession, user_id: uuid.UUID, today: date, *, steps: timedelta, closing: timedelta
) -> list[Due]:
    """Interviews, what they've planned from now on and what they've missed, and saved jobs that
    close. All are for so many days ahead."""
    steps_until = today + steps
    has_a_step = Application.next_on <= steps_until
    has_one = exists().where(
        Interview.application_id == Application.id, Interview.held_on.between(today, steps_until)
    )
    closes = and_(
        Application.stage == "saved",
        Job.closed_at.is_(None),
        JobRequirements.closes_on.between(today, today + closing),
    )
    rows = await session.execute(
        select_jobs(user_id).where(Application.stage != "closed", or_(has_a_step, has_one, closes))
    )
    interviews = await planned.of_everyone(session, user_id)
    now = await planned.now_for(session, user_id)
    found: list[Due] = []
    for each in rows:
        row = JobRow(*each)
        application = row.application
        assert application is not None
        if application.next_on and application.next_on <= steps_until:
            found.append(Due(row, application.next_on, application.next_step))
        found += [
            Due(row, each.held_on, planned.title_of(each), each)
            for each in interviews.get(application.id, ())
            if today <= each.held_on <= steps_until and not planned.is_over(each, now)
        ]
        if (on := last_day(row)) and today <= on <= today + closing:
            found.append(Due(row, on, None))
    return sorted(found, key=_in_order)


def _in_order(due: Due) -> tuple[date, time, int]:
    at = due.interview.starts_at if due.interview else None
    return due.on, at or time.min, due.row.job.id


def last_day(row: JobRow) -> date | None:
    """Until when they can still apply for a job that they've saved."""
    saved = row.application is not None and row.application.stage == "saved"
    return row.found.closes_on if saved and row.found and not row.job.closed_at else None


def reminders(due: Sequence[Due], today: date, web: str) -> Listing:
    return Listing("Coming up", tuple(_reminder(each, today, web) for each in due[:MOST_REMINDERS]))


def _reminder(due: Due, today: date, web: str) -> Item:
    assert due.row.application is not None
    days = (due.on - today).days
    near = {-1: "Yesterday", 0: "Today", 1: "Tomorrow"}
    page = f"{web}/applications/{due.row.application.id}"
    return Item(
        due.step or "Last day to apply",
        about=f"{tidy_line(due.row.job.title, 90)}, {due.row.job.company_name}",
        url=f"{page}/interview" if due.interview else page,
        when=near.get(days, f"{due.on:%a %-d %b}"),
        late=days < 0,
    )


async def next_steps(session: AsyncSession, user_id: uuid.UUID, web: str) -> Listing:
    """What they've left lying."""
    return Listing(
        "Next steps", tuple(_step(each, web) for each in await find_nudges(session, user_id))
    )


def _step(nudge: Nudge, web: str) -> Item:
    page = f"applications/{nudge.application_id}" if nudge.application_id else "today"
    if nudge.kind in ("plan", "follow_up"):
        page += "#next-step"
    if nudge.kind == "look_back":
        page += "/interview"
    return Item(nudge.title, about=nudge.text, url=f"{web}/{page}")
