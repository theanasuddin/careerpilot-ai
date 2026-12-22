"""Does the agent work with the models as they are today? POST /internal/check-agent gives it
a goal for a made-up person, over the jobs that are really open, and tells how it went.

The person is stored only while the check runs, says yes to everything the agent proposes, and
is deleted along with what it changed.
"""

import json
import time
import uuid
from dataclasses import asdict, dataclass, field
from datetime import timedelta
from typing import Any

from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from careerpilot.agent import run
from careerpilot.agent.desk import open_desk
from careerpilot.agent.jobs import Wanted, find_jobs
from careerpilot.agent.run import Reply
from careerpilot.agent.steps import Steps
from careerpilot.applications import board
from careerpilot.applications.board import Stage
from careerpilot.core.config import Settings
from careerpilot.db.models import Application
from careerpilot.jobs.search import read_viewer
from careerpilot.llm.router import only
from careerpilot.profile.sample import calls_of, made_up_person, unanswered

SAMPLE_GOAL = "Find new backend jobs in Tampere that don't need Finnish and shortlist five"
# Where the jobs that suit them best stand: the stage, since how many days, and what's next.
SAMPLE_BOARD: tuple[tuple[Stage, int, str | None], ...] = (
    ("applied", 19, None),
    ("interview", 3, "Call Laura about the team"),
    ("applied", 4, None),
    ("saved", 2, None),
    ("saved", 1, None),
)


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
    *,
    with_board: bool = False,
    model: str | None = None,
    effort: str | None = None,
) -> AgentCheck:
    """`model` is part of the name of the only model to ask, and `effort` how long it thinks.
    None for the usual ones."""
    models = only("run_agent", model, effort)
    async with made_up_person(sessions) as user_id:
        if with_board:
            await _fill_board(sessions, user_id)
        started = time.monotonic()
        steps = Steps()
        desk = await open_desk(sessions, settings, user_id, steps)
        outcome = await run.pursue(desk, goal, models=models)
        while outcome.status == "waiting":
            # As it comes back from the database.
            paused = json.loads(json.dumps(outcome.paused))
            waiting = [step for step in steps.all if step.status == "waiting"]
            replies = [Reply(step.call_id or "", yes=True) for step in waiting]
            outcome = await run.pursue(desk, goal, paused=paused, replies=replies, models=models)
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


async def _fill_board(sessions: async_sessionmaker[AsyncSession], user_id: uuid.UUID) -> None:
    async with sessions() as session:
        found = await find_jobs(session, await read_viewer(session, user_id), Wanted())
        today = await board.today_for(session, user_id)
        for row, (stage, days, step) in zip(found.rows, SAMPLE_BOARD, strict=False):
            application = await board.keep(session, user_id, row.job.id)
            since = timedelta(days=days)
            if stage != "saved":
                await board.move(session, application, stage, None, today=today - since)
            if step:
                await board.plan(session, application, step, today + timedelta(days=1))
            await session.execute(
                update(Application)
                .where(Application.id == application.id)
                .values(moved_at=Application.moved_at - since)
            )
        await session.commit()
