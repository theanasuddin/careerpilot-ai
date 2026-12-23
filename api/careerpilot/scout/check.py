"""Does the daily round pick well with the models as they are today?

POST /internal/check-picks makes one for a made-up person, over the jobs that are really
open, and tells what it picked and why.
"""

import time
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from careerpilot.core.config import Settings
from careerpilot.db.models import Job
from careerpilot.llm.router import only
from careerpilot.profile.sample import calls_of, made_up_person, unanswered
from careerpilot.scout.round import make_round


@dataclass
class PicksCheck:
    text: str
    jobs: list[str] = field(default_factory=list)
    steps: list[dict[str, Any]] = field(default_factory=list)
    seconds: float = 0.0
    tokens: int = 0
    unanswered: list[str] = field(default_factory=list)


async def check_picks(
    sessions: async_sessionmaker[AsyncSession],
    settings: Settings,
    *,
    model: str | None = None,
    effort: str | None = None,
) -> PicksCheck:
    """`model` is part of the name of the only model to ask, and `effort` how long it thinks.
    None for the usual ones."""
    models = only("pick_jobs", model, effort)
    async with made_up_person(sessions) as user_id:
        started = time.monotonic()
        # The last try, so it doesn't wait for a model that's busy.
        made = await make_round(
            sessions, settings, user_id, datetime.now(UTC).date(), attempt=99, models=models
        )
        if made is None:
            return PicksCheck("There was nothing to go by.")
        check = PicksCheck(made.text, seconds=round(time.monotonic() - started, 1))
        async with sessions() as session:
            for note in made.notes:
                job = await session.get_one(Job, note.job_id)
                check.jobs.append(
                    f"#{job.id} {job.title} at {job.company_name}"
                    f"{', new' if job.id in made.new else ''}: {note.text}"
                    f"{'' if note.by_model else ' (rules)'}"
                )
        check.steps = [
            {key: value for key, value in asdict(step).items() if value} for step in made.steps
        ]
        calls = await calls_of(sessions, user_id)
        check.tokens = sum(call.input_tokens + call.output_tokens for call in calls)
        check.unanswered = unanswered(calls)
        return check
