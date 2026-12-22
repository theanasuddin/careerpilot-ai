"""What the tools of one run share: whose run it is, and what it has seen so far."""

import uuid
from collections.abc import Iterable
from dataclasses import asdict, dataclass, field
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from careerpilot.agent.plain import tidy_line
from careerpilot.agent.steps import Steps
from careerpilot.db.models import Preferences
from careerpilot.db.repositories import get_preferences
from careerpilot.jobs.search import JobRow, Viewer, read_viewer
from careerpilot.profile.store import ProfileParts, read_parts


@dataclass(frozen=True)
class SeenJob:
    title: str
    company: str
    score: int | None


@dataclass
class Desk:
    sessions: async_sessionmaker[AsyncSession]
    user_id: uuid.UUID
    viewer: Viewer
    parts: ProfileParts
    preferences: Preferences
    steps: Steps
    run_id: uuid.UUID | None = None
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
    # All that the tools have said, to hold the answer to.
    told: list[str] = field(default_factory=list)
    # Which of the jobs in a proposal the person ticked, by the call that proposed them.
    ticked: dict[str, list[int]] = field(default_factory=dict)
    # Whether they asked for jobs to be saved.
    wants_saved: bool = False
    # Calls that a tool couldn't do anything with, for whoever looks after the app.
    wrong_calls: list[str] = field(default_factory=list)

    def saw(self, rows: Iterable[JobRow]) -> list[int]:
        """Remember these jobs. Returns their IDs."""
        ids: list[int] = []
        for row in rows:
            fit = self.viewer.fit(row)
            self.seen[row.job.id] = SeenJob(
                title=tidy_line(row.job.title, 120),
                company=row.job.company_name,
                score=fit.total if fit else None,
            )
            ids.append(row.job.id)
        return ids

    def tells(self, text: str) -> str:
        self.told.append(text)
        return text

    def notes(self) -> dict[str, Any]:
        """What to keep while the run waits for the person."""
        return {
            "seen": {str(job_id): asdict(job) for job_id, job in self.seen.items()},
            "read": self.read,
            "last_found": self.last_found,
            "told": self.told,
            "wants_saved": self.wants_saved,
        }

    def remember(self, notes: dict[str, Any]) -> None:
        self.seen = {int(job_id): SeenJob(**job) for job_id, job in notes["seen"].items()}
        self.read, self.last_found = notes["read"], notes["last_found"]
        self.told, self.wants_saved = notes["told"], notes["wants_saved"]


async def open_desk(
    sessions: async_sessionmaker[AsyncSession],
    user_id: uuid.UUID,
    steps: Steps,
    run_id: uuid.UUID | None = None,
) -> Desk:
    """Bring the person's scores up to date and get their profile."""
    async with sessions() as session:
        viewer = await read_viewer(session, user_id)
        parts = await read_parts(session, user_id)
        preferences = await get_preferences(session, user_id)
    return Desk(
        sessions=sessions,
        user_id=user_id,
        viewer=viewer,
        parts=parts,
        preferences=preferences,
        steps=steps,
        run_id=run_id,
    )
