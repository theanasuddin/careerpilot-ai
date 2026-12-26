"""Do suggestions for a CV come out well with the models as they are today?

POST /internal/check-cv gets a made-up person's CV ready for a job that's really open, and
shows every change with its reasons.
"""

import time
from contextlib import suppress
from dataclasses import asdict, dataclass, field
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from landswell.core.config import Settings
from landswell.cv.rules import gaps
from landswell.cv.tailor import Tailor
from landswell.db.models import Application
from landswell.letters.check import an_ad
from landswell.letters.sources import read_both_sides
from landswell.llm.router import ROUTES, NoModelAvailable, Routes, only
from landswell.profile.sample import calls_of, made_up_person, unanswered


@dataclass
class CvCheck:
    job: str
    changes: list[dict[str, Any]] = field(default_factory=list)
    # What the ad asks for and the made-up person doesn't have.
    gaps: list[str] = field(default_factory=list)
    seconds: float = 0.0
    tokens: int = 0
    steps: list[dict[str, Any]] = field(default_factory=list)
    unanswered: list[str] = field(default_factory=list)


async def check_cv(
    sessions: async_sessionmaker[AsyncSession],
    settings: Settings,
    *,
    job_id: int | None = None,
    model: str | None = None,
    effort: str | None = None,
) -> CvCheck | None:
    """`model` is part of the name of the only model to write, and `effort` how long it
    thinks. None for the usual ones, and for the newest ad that asks for Python."""
    if (job := await an_ad(sessions, job_id)) is None:
        return None
    check = CvCheck(f"{job.title}, {job.company_name}")
    async with made_up_person(sessions) as user_id, sessions() as session:
        sides = await read_both_sides(session, Application(user_id=user_id, job_id=job.id))
        routes: Routes = {**ROUTES, "suggest_cv": only("suggest_cv", model, effort)}
        tailor = Tailor(session, settings, sides, user_id=user_id, routes=routes)
        started = time.monotonic()
        with suppress(NoModelAvailable):
            await tailor.look()
        check.seconds = round(time.monotonic() - started, 1)
        check.gaps = gaps(sides.found, sides.person)
        shown = ("kind", "before", "after", "why", "doubts")
        check.changes = [
            {name: value for name in shown if (value := getattr(change, name))}
            for change in tailor.changes
        ]
        check.steps = [
            {key: value for key, value in asdict(step).items() if value} for step in tailor.steps
        ]
        calls = await calls_of(sessions, user_id)
        check.tokens = sum(call.input_tokens + call.output_tokens for call in calls)
        check.unanswered = unanswered(calls)
    return check
