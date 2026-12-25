"""What slips on a board: a letter that's ready and never went out, an application nobody
answered, an interview with nothing planned.

These are rules, so they cost nothing and say the same every time. What someone has planned
themselves comes with its day, and isn't in here.
"""

import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from typing import Literal
from zoneinfo import ZoneInfo

from sqlalchemy import exists, func, not_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from landswell.cv import store as cvs
from landswell.db.models import Application, Interview, Job, JobFeedback, Preferences, PutOff
from landswell.interviews import planned
from landswell.jobs.search import JobRow, at_companies, select_jobs
from landswell.letters import store as letters
from landswell.llm.plain import tidy_line

Kind = Literal["look_back", "plan", "send_it", "finish", "follow_up", "skip_employer", "decide"]
# The most pressing first, and how long each stays away after "Not now".
QUIET: dict[Kind, timedelta] = {
    "look_back": timedelta(days=30),
    "plan": timedelta(days=3),
    "send_it": timedelta(days=3),
    "finish": timedelta(days=5),
    "follow_up": timedelta(days=7),
    "skip_employer": timedelta(days=90),
    "decide": timedelta(days=14),
}
MOST = 3
# How long we wait before we say anything.
UNPLANNED, UNSENT, UNFINISHED = timedelta(days=1), timedelta(days=2), timedelta(days=5)
UNDECIDED, UNANSWERED = timedelta(days=10), timedelta(days=14)
# As long as people remember what they were asked.
JUST_NOW = timedelta(days=4)
# This many jobs at one employer turned down, none of them liked, says something about the
# employer.
TURNED_DOWN, LATELY = 3, timedelta(days=90)


@dataclass(frozen=True)
class Nudge:
    kind: Kind
    # To put it off with, "follow_up:<application>".
    key: str
    # "No answer yet from Example Oy"
    title: str
    # "You applied for Data Engineer 16 days ago."
    text: str
    application_id: uuid.UUID | None = None
    employer: str | None = None


async def find_nudges(session: AsyncSession, user_id: uuid.UUID) -> list[Nudge]:
    """The few that matter most, without those they've put off."""
    wants = await session.get(Preferences, user_id)
    if wants is None:
        return []
    now = datetime.now(UTC)
    zone = ZoneInfo(wants.timezone)
    drafts = await letters.standings(session, user_id)
    tailored = await cvs.standings(session, user_id)
    interviews = await planned.of_everyone(session, user_id)
    rows = await session.execute(
        select_jobs(user_id).where(Application.id.is_not(None), Application.stage != "closed")
    )
    found: list[tuple[int, Nudge]] = []
    for each in rows:
        row = JobRow(*each)
        application = row.application
        assert application is not None
        papers = _Papers(drafts.get(application.id), tailored.get(application.id))
        if nudge := _about(row, papers, interviews.get(application.id, ()), now, zone):
            found.append(nudge)
    found += await _employers(session, user_id, wants.excluded_companies, now)
    off = set(
        await session.scalars(
            select(PutOff.key).where(PutOff.user_id == user_id, PutOff.until > func.now())
        )
    )
    order = list(QUIET)
    waiting = [each for each in found if each[1].key not in off]
    # Of the same kind, whatever has waited longest.
    waiting.sort(key=lambda each: (order.index(each[1].kind), -each[0], each[1].key))
    return [nudge for _, nudge in waiting[:MOST]]


async def put_off(session: AsyncSession, user_id: uuid.UUID, key: str) -> None:
    """They don't want to hear about it now."""
    quiet = next((time for kind, time in QUIET.items() if key.startswith(f"{kind}:")), None)
    if quiet is None:
        return
    until = datetime.now(UTC) + quiet
    await session.execute(
        insert(PutOff)
        .values(user_id=user_id, key=key[:200], until=until)
        .on_conflict_do_update(index_elements=["user_id", "key"], set_={"until": until})
    )


@dataclass(frozen=True)
class _Papers:
    """The letter and the CV for one application."""

    letter: letters.Standing | None
    cv: cvs.CvStanding | None

    @property
    def ready(self) -> str:
        """What could go out: "CV and letter". Nothing can while one of them needs work."""
        letter = self.letter is not None and self.letter.state == "approved"
        cv = self.cv is not None and self.cv.state == "ready"
        if (self.letter and not letter) or (self.cv and not cv and not letter):
            return ""
        return " and ".join(name for name, done in (("CV", cv), ("letter", letter)) if done)

    def touched(self, before: datetime) -> datetime:
        return max([before, *(paper.at for paper in (self.letter, self.cv) if paper)])


def _about(
    row: JobRow,
    papers: _Papers,
    interviews: Sequence[Interview],
    now: datetime,
    zone: ZoneInfo,
) -> tuple[int, Nudge] | None:
    """What slips with one application, and for how many days it has."""
    application, job = row.application, row.job
    assert application is not None
    if application.next_step:
        return None
    today = now.astimezone(zone).date()
    stage = application.stage
    title, company = tidy_line(job.title, 90), tidy_line(job.company_name, 60)

    def since(moment: datetime) -> int:
        return (today - moment.astimezone(zone).date()).days

    def nudge(kind: Kind, days: int, said: str, text: str) -> tuple[int, Nudge]:
        # An interview that was put off says nothing about the offer that follows.
        key = f"{kind}:{application.id}" + (f":{stage}" if kind == "plan" else "")
        return days, Nudge(kind, key, said, text, application.id, job.company_name)

    if stage == "interview" and interviews:
        here = now.astimezone(zone)
        last = planned.last_of(interviews, here)
        if last is None or planned.next_of(interviews, here):
            return None
        days = (today - last.held_on).days
        if days <= JUST_NOW.days:
            key = f"look_back:{application.id}:{last.id}"
            waits = "Write down what they asked while you remember it, and when you'll hear back."
            said = f"How did it go at {company}?"
            return days, Nudge("look_back", key, said, waits, application.id, job.company_name)
        waits = f"Your last interview for {title} was {days} days ago, and nothing is planned."
        return nudge("plan", days, f"What's next with {company}?", waits)
    if stage in ("interview", "offer"):
        days = since(application.updated_at)
        said = f"What's next with {company}?"
        waits = (
            f"You're at interviews for {title}, and nothing is planned."
            if stage == "interview"
            else f"You have an offer for {title}. When do they want an answer?"
        )
        return nudge("plan", days, said, waits) if days >= UNPLANNED.days else None
    if stage == "applied":
        days = (today - application.applied_on).days if application.applied_on else 0
        said = f"No answer yet from {company}"
        waits = f"You applied for {title} {days} days ago."
        return nudge("follow_up", days, said, waits) if days >= UNANSWERED.days else None
    if stage != "saved" or not _still_open(row, today):
        return None
    days = since(papers.touched(application.moved_at))
    if papers.ready:
        both = " and " in papers.ready
        said = f"Your {papers.ready} for {company} {'are' if both else 'is'} ready to go"
        waits = f"{title}. {'They have' if both else 'It has'} been ready for {days} days."
        return nudge("send_it", days, said, waits) if days >= UNSENT.days else None
    if papers.letter or papers.cv:
        said = f"Finish your application to {company}"
        waits = f"You last worked on {title} {days} days ago."
        return nudge("finish", days, said, waits) if days >= UNFINISHED.days else None
    if days >= UNDECIDED.days:
        said = f"Still interested in {company}?"
        return nudge("decide", days, said, f"You saved {title} {days} days ago.")
    return None


def _still_open(row: JobRow, today: date) -> bool:
    closes_on = row.found.closes_on if row.found else None
    return row.job.closed_at is None and (closes_on is None or closes_on >= today)


async def _employers(
    session: AsyncSession, user_id: uuid.UUID, skipped: Sequence[str], now: datetime
) -> list[tuple[int, Nudge]]:
    """Those whose jobs they keep turning down, while there are more of them to come."""
    lately = func.count().filter(JobFeedback.updated_at > now - LATELY)
    other = aliased(Job)
    here = other.company_name == Job.company_name
    on_the_board = exists().where(
        here, Application.job_id == other.id, Application.user_id == user_id
    )
    judged = select(JobFeedback.job_id).where(JobFeedback.user_id == user_id)
    more_to_come = exists().where(here, other.closed_at.is_(None), other.id.not_in(judged))
    query = (
        select(Job.company_name, lately)
        .join(JobFeedback, JobFeedback.job_id == Job.id)
        .where(JobFeedback.user_id == user_id)
        .group_by(Job.company_name)
        .having(
            func.bool_and(JobFeedback.verdict == "bad"),
            lately >= TURNED_DOWN,
            ~on_the_board,
            more_to_come,
        )
    )
    if skipped:
        query = query.where(not_(at_companies(skipped)))
    return [
        (
            count,
            Nudge(
                "skip_employer",
                f"skip_employer:{company.lower()}",
                f"You've turned down {count} jobs at {company}",
                "Its other jobs can stay out of your lists.",
                employer=company,
            ),
        )
        for company, count in await session.execute(query)
    ]
