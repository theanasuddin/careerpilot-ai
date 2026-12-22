"""Does the agent work with the models as they are today? POST /internal/check-agent gives it
a goal for a made-up person, over the jobs that are really open, and tells how it went.

The person is stored only while the check runs, says yes to everything the agent proposes, and
is deleted along with what it changed.
"""

import json
import time
import uuid
from dataclasses import asdict, dataclass, field, replace
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from careerpilot.agent.desk import open_desk
from careerpilot.agent.run import Reply, pursue
from careerpilot.agent.steps import Steps
from careerpilot.core.config import Settings
from careerpilot.db.models import (
    ModelCall,
    Preferences,
    Profile,
    ProfileItem,
    ProfileLanguage,
    ProfileSkill,
)
from careerpilot.llm.router import ROUTES
from careerpilot.profile.shapes import tidy_skills

SAMPLE_GOAL = "Find new backend jobs in Tampere that don't need Finnish and shortlist five"
SAMPLE_JOBS = (
    ("experience", "Software Developer", "Example Oy", "2024-08", None, (
        "Built a booking service in Python and FastAPI with a PostgreSQL database.",
        "Moved four services to Docker and set up tests that run on every pull request.",
    )),
    ("experience", "Teaching Assistant", "Example University", "2023-09", "2024-05", (
        "Helped 80 students with their first Java course.",
    )),
    ("project", "Bus times on a map", None, "2024", None, (
        "Shows where the buses of a city are, with React, TypeScript and Leaflet.",
    )),
    ("education", "MSc Computer Science", "Example University", "2022", "2024", ()),
)  # fmt: skip
SAMPLE_SKILLS = [
    "Python", "FastAPI", "PostgreSQL", "SQL", "Docker", "Git", "Java", "TypeScript", "React",
    "REST APIs", "GitHub Actions", "Linux",
]  # fmt: skip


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
    models = tuple(each for each in ROUTES["run_agent"] if model is None or model in each.label)
    if effort:
        models = tuple(
            replace(each, options={**each.options, "reasoning_effort": effort}) for each in models
        )
    user_id = uuid.uuid4()
    await _add_person(sessions, user_id)
    started = time.monotonic()
    try:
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
            unanswered=await _unanswered(sessions, user_id),
            wrong_calls=desk.wrong_calls,
            tokens=steps.tokens,
        )
    finally:
        async with sessions() as session:
            await session.execute(delete(Profile).where(Profile.user_id == user_id))
            await session.commit()


async def _unanswered(sessions: async_sessionmaker[AsyncSession], user_id: uuid.UUID) -> list[str]:
    async with sessions() as session:
        calls = await session.scalars(
            select(ModelCall)
            .where(ModelCall.user_id == user_id, ModelCall.status != "ok")
            .order_by(ModelCall.id)
        )
        return [f"{call.model} {call.status}: {call.error}" for call in calls]


async def _add_person(sessions: async_sessionmaker[AsyncSession], user_id: uuid.UUID) -> None:
    async with sessions() as session:
        session.add(Profile(user_id=user_id, headline="Software developer", country="Finland"))
        await session.flush()
        session.add(
            Preferences(
                user_id=user_id,
                job_titles=["Backend Developer", "Software Engineer"],
                locations=["Tampere", "Helsinki"],
            )
        )
        for position, (kind, title, place, start, end, lines) in enumerate(SAMPLE_JOBS):
            session.add(
                ProfileItem(
                    user_id=user_id, kind=kind, position=position, title=title,
                    organization=place, start_date=start, end_date=end,
                    is_current=kind == "experience" and end is None, highlights=list(lines),
                )
            )  # fmt: skip
        session.add_all(
            ProfileSkill(user_id=user_id, slug=slug, name=name, position=position)
            for position, (slug, name) in enumerate(tidy_skills(SAMPLE_SKILLS))
        )
        session.add_all(
            ProfileLanguage(user_id=user_id, code=code, level=level, position=position)
            for position, (code, level) in enumerate((("en", "c1"), ("fi", "a2")))
        )
        await session.commit()
