"""Does the agent work with the models as they are today? POST /internal/check-agent gives it
a goal for a made-up person, over the jobs that are really open, and tells how it went.

The person is stored only while the check runs, says yes to everything the agent proposes, and
is deleted along with what it changed.
"""

import json
import time
from dataclasses import asdict, dataclass, field
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from careerpilot.agent.desk import open_desk
from careerpilot.agent.run import Reply, pursue
from careerpilot.agent.steps import Steps
from careerpilot.core.config import Settings
from careerpilot.llm.router import only
from careerpilot.profile.sample import calls_of, made_up_person, unanswered

SAMPLE_GOAL = "Find new backend jobs in Tampere that don't need Finnish and shortlist five"


@dataclass
class AgentCheck:
    goal: str
    status: str
    cut_short: str | None
    seconds: float
    # What the model wrote, and what was left of it after the checks.
    said: str
    answer: str
    jobs: list[str] = field(default_factory=list)
    dropped: list[str] = field(default_factory=list)
    steps: list[dict[str, Any]] = field(default_factory=list)
    # Every question to a model with its tokens, and the ones that got no answer.
    questions: list[dict[str, Any]] = field(default_factory=list)
    unanswered: list[str] = field(default_factory=list)
    wrong_calls: list[str] = field(default_factory=list)
    tokens: int = 0


async def check_agent(
    sessions: async_sessionmaker[AsyncSession],
    settings: Settings,
    goal: str = SAMPLE_GOAL,
    model: str | None = None,
    effort: str | None = None,
) -> AgentCheck:
    """`model` is part of the name of the only model to ask, and `effort` how long it thinks.
    None for the usual ones."""
    models = only("run_agent", model, effort)
    async with made_up_person(sessions) as user_id:
        started = time.monotonic()
        steps = Steps()
        desk = await open_desk(sessions, user_id, steps)
        outcome = await pursue(desk, settings, goal, models=models)
        while outcome.status == "waiting":
            # As it comes back from the database.
            paused = json.loads(json.dumps(outcome.paused))
            waiting = [step for step in steps.all if step.status == "waiting"]
            replies = [Reply(step.call_id or "", yes=True) for step in waiting]
            outcome = await pursue(
                desk, settings, goal, paused=paused, replies=replies, models=models
            )
        answer = outcome.answer
        return AgentCheck(
            goal=goal,
            status=outcome.status,
            cut_short=outcome.cut_short,
            seconds=round(time.monotonic() - started, 1),
            said=answer.said if answer else "",
            answer=answer.text if answer else "",
            jobs=[
                f"{desk.seen[note.job_id].title} at {desk.seen[note.job_id].company} "
                f"({desk.seen[note.job_id].score}): {note.text}"
                + ("" if note.by_model else " (rules)")
                for note in (answer.jobs if answer else ())
            ],
            dropped=list(answer.dropped) if answer else [],
            steps=[
                {key: value for key, value in asdict(step).items() if value and key != "asked"}
                for step in steps.all
            ],
            questions=[asdict(question) for question in steps.answers],
            unanswered=unanswered(await calls_of(sessions, user_id)),
            wrong_calls=desk.wrong_calls,
            tokens=steps.tokens,
        )
