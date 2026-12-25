"""What the tools of one run share: whose run it is, and what it has seen so far."""

import uuid
from collections import Counter
from collections.abc import Iterable, Mapping
from dataclasses import asdict, dataclass, field
from datetime import date, datetime
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from landswell.agent.deadline import Deadline
from landswell.agent.stages import how_it_stands, whats_next
from landswell.agent.steps import Steps
from landswell.applications.board import Stage, count_stages
from landswell.core.config import Settings
from landswell.db.models import Application, Interview, Preferences
from landswell.db.repositories import get_preferences
from landswell.interviews import planned
from landswell.jobs.finding import links_in
from landswell.jobs.search import JobRow, Viewer, read_viewer, select_jobs
from landswell.letters.text import sentences_of
from landswell.llm.plain import tidy_line
from landswell.profile.store import ProfileParts, read_parts
from landswell.sources.text import fold

# What people call any job.
_IN_ANY_TITLE = {
    "a", "an", "and", "at", "developer", "engineer", "for", "in", "job", "junior", "lead", "of",
    "position", "role", "senior", "software", "the", "to", "work", "with",
}  # fmt: skip
# How many characters may stand between a job's title and its employer in a text.
CLOSE_BY = 40


@dataclass(frozen=True)
class SeenJob:
    title: str
    company: str
    score: int | None

    def __str__(self) -> str:
        return f"{self.title} at {self.company}"


@dataclass
class Desk:
    sessions: async_sessionmaker[AsyncSession]
    settings: Settings
    user_id: uuid.UUID
    viewer: Viewer
    parts: ProfileParts
    preferences: Preferences
    # How many jobs are on their board, by stage.
    board: Mapping[Stage, int]
    steps: Steps
    run_id: uuid.UUID | None = None
    deadline: Deadline = field(default_factory=Deadline)
    # What the person typed: the goal, the one before it, and what came with a yes or a no.
    they_wrote: list[str] = field(default_factory=list)
    # How many of those came with a yes or a no. They're the last ones.
    comments: int = 0
    # Their next interviews by application, the soonest first, and the jobs those are for.
    ahead: dict[uuid.UUID, Interview] = field(default_factory=dict)
    invited_to: list[int] = field(default_factory=list)
    # Jobs that a tool has returned in this run or the one before it. An answer can't name
    # any other.
    seen: dict[int, SeenJob] = field(default_factory=dict)
    # Jobs whose ad the agent has read, not just a row about it.
    read: list[int] = field(default_factory=list)
    # The jobs in the answer before this one, when this is a question about it.
    earlier: frozenset[int] = frozenset()
    # The jobs of the last search that found any, and every search with the jobs it showed.
    last_found: list[int] = field(default_factory=list)
    searches: list[tuple[Any, list[int]]] = field(default_factory=list)
    # How the applications for those jobs stand, for the ones on the person's board.
    stands: dict[int, str] = field(default_factory=dict)
    # All that the tools have said, to hold the answer to.
    told: list[str] = field(default_factory=list)
    # Which of the jobs in a proposal the person ticked, by the call that proposed them.
    ticked: dict[str, list[int]] = field(default_factory=dict)
    # What they asked for, by the tool that does it, and which of those tools were called.
    wants: frozenset[str] = frozenset()
    tried: set[str] = field(default_factory=set)
    # Weak matches that the agent wanted to save, and was told so.
    warned: set[int] = field(default_factory=set)
    # Days that the agent gave an interview and that the person hasn't written, by job. It was
    # told so.
    doubted: set[tuple[int, date]] = field(default_factory=set)
    # Calls that a tool couldn't do anything with, for whoever looks after the app.
    wrong_calls: list[str] = field(default_factory=list)

    @property
    def now(self) -> datetime:
        """What the person's own clock says."""
        return datetime.now(ZoneInfo(self.preferences.timezone))

    @property
    def today(self) -> date:
        """The day it is where the person lives."""
        return self.now.date()

    @property
    def lately(self) -> list[str]:
        """What the person typed, the latest first. What they say with a no puts right what they
        said before."""
        first = len(self.they_wrote) - self.comments
        return [*reversed(self.they_wrote[first:]), *self.they_wrote[:first]]

    @property
    def links(self) -> list[str]:
        """The web addresses that the person wrote, in their order."""
        return list(dict.fromkeys(link for text in self.they_wrote for link in links_in(text)))

    @property
    def knows(self) -> set[int]:
        """The jobs it has read about, in this run or for the answer before it."""
        return {*self.read, *self.earlier}

    def meant(self, text: str, among: Iterable[int]) -> list[int]:
        """Which of these jobs a text names, by employer and title: "the Canonical container
        images job". More than one when it could be any of them, and none when it's unclear."""
        words = {
            job_id: {*fold(str(self.seen[job_id])).split()} - _IN_ANY_TITLE for job_id in among
        }
        said = {*fold(text).split()}
        # A word that only one of them has says more than one they share.
        shared = Counter(word for each in words.values() for word in each)
        points = {
            job_id: sum(1 / shared[word] for word in each & said) for job_id, each in words.items()
        }
        most = max(points.values(), default=0.0)
        return [job_id for job_id, got in points.items() if got == most] if most >= 0.5 else []

    def named_in(self, text: str) -> list[int]:
        """The jobs that a text names by title, with the employer close by. In its order."""
        said = f" {fold(text)} "
        titles: dict[str, list[int]] = {}
        employers = {job_id: f" {fold(job.company)} " for job_id, job in self.seen.items()}
        # Two ads can have the same title and employer. The one on their board is meant then.
        for job_id in sorted(self.seen, key=lambda job_id: job_id not in self.stands):
            title = f" {fold(self.seen[job_id].title)} "
            if title.strip() and employers[job_id].strip():
                titles.setdefault(title, []).append(job_id)

        def apart(job_id: int, begin: int, end: int) -> int:
            employer = employers[job_id]
            after, before = said.find(employer, end - 1), said.rfind(employer, 0, begin + 1)
            gaps = [after - end] if after >= 0 else []
            gaps += [begin - before - len(employer)] if before >= 0 else []
            return min(gaps, default=CLOSE_BY + 1)

        places: dict[int, int] = {}
        # "Senior Data Engineer" isn't the job that's called "Data Engineer".
        for title in sorted(titles, key=len, reverse=True):
            begin = said.find(title)
            while begin >= 0:
                end = begin + len(title)
                closest = min(titles[title], key=lambda job_id: apart(job_id, begin, end))
                if apart(closest, begin, end) <= CLOSE_BY:
                    places.setdefault(closest, begin)
                said = f"{said[:begin]}{' ' * len(title)}{said[end:]}"
                begin = said.find(title)
        return sorted(places, key=lambda job_id: places[job_id])

    def saw(self, rows: Iterable[JobRow]) -> list[int]:
        """Remember these jobs, and how it stands with them. Returns their IDs."""
        ids: list[int] = []
        for row in rows:
            fit = self.viewer.fit(row)
            self.seen[row.job.id] = SeenJob(
                title=tidy_line(row.job.title, 120),
                company=row.job.company_name,
                score=fit.total if fit else None,
            )
            if row.application:
                self.stands[row.job.id] = "; ".join([self.standing(row), *self.whats_next(row)])
            else:
                # They may have taken it off their board while a run waited for them.
                self.stands.pop(row.job.id, None)
            ids.append(row.job.id)
        return ids

    def standing(self, row: JobRow) -> str:
        """How the application for a job stands. Empty when it isn't on their board."""
        if row.application is None:
            return ""
        return how_it_stands(row, self.today, self.preferences.timezone)

    def whats_next(self, row: JobRow) -> list[str]:
        if row.application is None:
            return []
        return whats_next(row.application, self.ahead.get(row.application.id), self.today)

    async def look_ahead(self, session: AsyncSession) -> None:
        """Get to know their next interviews, as they are now."""
        self.ahead = await planned.ahead_for(session, self.user_id, self.now)
        there = select_jobs(self.user_id).where(Application.id.in_(self.ahead))
        rows = {
            row.application.id: row
            for each in await session.execute(there)
            if (row := JobRow(*each)).application
        }
        self.invited_to = self.saw(rows[each] for each in self.ahead)

    def tells(self, text: str) -> str:
        self.told.append(text)
        return text

    def quoted(self, text: str) -> str:
        """The sentences of a text that the person really wrote. Models like to add their own."""
        wrote = f" {' '.join(fold(each) for each in self.they_wrote)} "
        said = [each for line in text.splitlines() for each in sentences_of(line)]
        return " ".join(each for each in said if fold(each) and f" {fold(each)} " in wrote)

    def notes(self) -> dict[str, Any]:
        """What to keep while the run waits for the person."""
        return {
            "seen": {str(job_id): asdict(job) for job_id, job in self.seen.items()},
            "read": self.read,
            "last_found": self.last_found,
            "stands": {str(job_id): said for job_id, said in self.stands.items()},
            "told": self.told,
            "wants": sorted(self.wants),
        }

    def remember(self, notes: dict[str, Any]) -> None:
        """The other way round. A run can wait for longer than this code stays as it is, so what
        came to the notes later may not be there."""
        self.seen = {int(job_id): SeenJob(**job) for job_id, job in notes["seen"].items()}
        self.read, self.last_found, self.told = notes["read"], notes["last_found"], notes["told"]
        self.stands = {int(job_id): said for job_id, said in notes.get("stands", {}).items()}
        self.wants = frozenset(notes.get("wants", ()))


async def open_desk(
    sessions: async_sessionmaker[AsyncSession],
    settings: Settings,
    user_id: uuid.UUID,
    steps: Steps,
    run_id: uuid.UUID | None = None,
) -> Desk:
    """Bring the person's scores up to date and get their profile."""
    async with sessions() as session:
        viewer = await read_viewer(session, user_id)
        parts = await read_parts(session, user_id)
        preferences = await get_preferences(session, user_id)
        desk = Desk(
            sessions=sessions,
            settings=settings,
            user_id=user_id,
            viewer=viewer,
            parts=parts,
            preferences=preferences,
            board=await count_stages(session, user_id),
            steps=steps,
            run_id=run_id,
        )
        await desk.look_ahead(session)
    return desk
