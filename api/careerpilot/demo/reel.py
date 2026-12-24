"""The agent in the demo: real runs on a copy of Mira's search, recorded now and then, and
played back for whoever gives the agent the same goal.

A recording has every state of every step, so visitors watch what people with an account
watch, only without the wait for a model. What a run saves is saved again on the visitor's own
board, once they've said yes themselves.
"""

import asyncio
import json
import logging
import time
import uuid
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import asdict, dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, TypedDict

from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from careerpilot.agent.runs import steps_of, store_step
from careerpilot.agent.steps import Step, Steps
from careerpilot.applications import board
from careerpilot.core.config import Settings
from careerpilot.core.live import Live, Tell
from careerpilot.db.models import AgentRun, AgentStep, DemoRun, Job
from careerpilot.demo.stage import VERSION, ZONE
from careerpilot.demo.visitors import own_copy
from careerpilot.llm.router import Model

log = logging.getLogger(__name__)

# After this long, other jobs would come out on top.
GETS_OLD = timedelta(days=7)
# Nobody has to wait for a model that has answered already. The longest pause before a step
# changes, and the longest run, in seconds.
PAUSE, WHOLE_RUN = 2.5, 25.0


@dataclass(frozen=True)
class Goal:
    text: str
    # An answer about her board names days that are another day's tomorrow.
    of_the_day: bool = False
    # Visitors should see that it asks before it saves anything, so a run that doesn't is no use.
    saves: bool = False


GOALS = (
    Goal(
        "Find new backend jobs in Tampere or Helsinki that don't need Finnish and shortlist five",
        saves=True,
    ),
    Goal("Which of my applications need a follow-up?", of_the_day=True),
    Goal("What should I learn next to get more strong matches?"),
)


class NotKept(Exception):
    """A run that isn't fit to be shown, and when it's worth trying again."""

    def __init__(self, reason: str, retry_at: datetime | None = None) -> None:
        super().__init__(reason)
        self.retry_at = retry_at


class Frame(TypedDict):
    # How many milliseconds after the one before.
    after: int
    # The values of a Step as they were then.
    step: dict[str, Any]


# Recording


async def goals_to_record(session: AsyncSession, now: datetime | None = None) -> list[Goal]:
    """Those without a recording, or with one that's out of date."""
    now = now or datetime.now(UTC)
    there = {run.goal: run for run in await session.scalars(select(DemoRun))}
    named = {job_id for run in there.values() for job_id in _jobs_in(run)}
    gone = set(
        await session.scalars(select(Job.id).where(Job.id.in_(named), Job.closed_at.is_not(None)))
    )

    def is_old(goal: Goal) -> bool:
        run = there.get(goal.text)
        return (
            run is None
            or run.story != VERSION
            or run.made_at < now - GETS_OLD
            or (goal.of_the_day and not _same_day(run.made_at, now))
            or not gone.isdisjoint(_jobs_in(run))
        )

    return [goal for goal in GOALS if is_old(goal)]


def _jobs_in(run: DemoRun) -> set[int]:
    return {job["job_id"] for job in run.answer["jobs"]}


def _same_day(one: datetime, other: datetime) -> bool:
    return one.astimezone(ZONE).date() == other.astimezone(ZONE).date()


async def record(
    sessions: async_sessionmaker[AsyncSession],
    settings: Settings,
    goal: Goal,
    *,
    models: tuple[Model, ...] | None = None,
) -> None:
    """Have the agent work on a goal, say yes to what it wants to save, and keep how it went.
    Raises NotKept when it didn't go well. Then the one before stays."""
    # It takes a second or two to load, and nothing else in the demo needs it.
    from careerpilot.agent.desk import open_desk
    from careerpilot.agent.run import Reply, pursue

    frames: list[Frame] = []
    waits: set[int] = set()
    last = time.monotonic()

    async def listen(step: Step) -> None:
        nonlocal last
        now = time.monotonic()
        # The free models are often busy for a minute. Nobody has to sit through that again.
        if step.kind == "wait":
            waits.add(step.position)
        else:
            position = step.position - sum(wait < step.position for wait in waits)
            # A copy, because the step goes on changing.
            shown = asdict(step) | {"position": position}
            frames.append({"after": round((now - last) * 1000), "step": shown})
        last = now

    started = time.monotonic()
    async with own_copy(sessions) as user_id:
        steps = Steps(listen)
        desk = await open_desk(sessions, settings, user_id, steps)
        outcome = await pursue(desk, goal.text, models=models)
        while outcome.status == "waiting":
            # As it comes back from the database.
            paused = json.loads(json.dumps(outcome.paused))
            replies = [
                Reply(step.call_id or "", yes=True)
                for step in steps.all
                if step.status == "waiting"
            ]
            outcome = await pursue(desk, goal.text, paused=paused, replies=replies, models=models)
    if outcome.status != "done" or outcome.answer is None or outcome.cut_short:
        ended = outcome.cut_short or outcome.status
        raise NotKept(f"It ended early ({ended}).", outcome.retry_at)
    if wrong := _not_for_show(steps.all, goal):
        raise NotKept(wrong)
    answers = steps.answers
    waited = sum(step.milliseconds for step in steps.all if step.kind == "wait")
    values = {
        "frames": frames,
        "story": VERSION,
        "answer": {
            "text": outcome.answer.text,
            "jobs": [asdict(note) for note in outcome.answer.jobs],
        },
        "models": list(dict.fromkeys(answer.model for answer in answers)),
        "input_tokens": sum(answer.input_tokens for answer in answers),
        "cached_tokens": sum(answer.cached_tokens for answer in answers),
        "output_tokens": sum(answer.output_tokens for answer in answers),
        "milliseconds": round((time.monotonic() - started) * 1000) - waited,
    }
    async with sessions() as session:
        await session.execute(
            insert(DemoRun)
            .values(goal=goal.text, **values)
            .on_conflict_do_update(index_elements=["goal"], set_=values | {"made_at": func.now()})
        )
        await session.commit()


def _not_for_show(steps: Iterable[Step], goal: Goal) -> str | None:
    """Nothing went wrong in it, and we can do again what it did."""
    for step in steps:
        if step.status != "done":
            return f"\u201c{step.title}\u201d {step.status}."
        if step.proposal and "jobs" not in step.proposal:
            return f"It changed something: \u201c{step.title}\u201d."
    questions = sum(step.proposal is not None for step in steps)
    if questions > 1:
        return "It asked for a yes more than once."
    if goal.saves and not questions:
        return "It saved nothing."
    return None


# Playing back


async def goals_on_show(session: AsyncSession, now: datetime | None = None) -> list[str]:
    """What a visitor can give the agent to do, in the order of GOALS."""
    # Yesterday's is good enough until today's is there.
    lately = (now or datetime.now(UTC)) - timedelta(days=2)
    made = {goal: at for goal, at in await session.execute(select(DemoRun.goal, DemoRun.made_at))}
    return [
        goal.text
        for goal in GOALS
        if goal.text in made and (made[goal.text] > lately or not goal.of_the_day)
    ]


def replay(sessions: async_sessionmaker[AsyncSession], run_id: uuid.UUID) -> Live:
    """Play the recording for a visitor's run, or go on with it after their yes or no."""
    return Live(run_id, lambda tell: _play(sessions, run_id, tell))


async def _play(sessions: async_sessionmaker[AsyncSession], run_id: uuid.UUID, tell: Tell) -> None:
    async with sessions() as session:
        run = await session.get_one(AgentRun, run_id)
        recorded = await session.get_one(DemoRun, run.goal)
        answered = await steps_of(session, run_id, "approved", "declined")
    frames: Sequence[Frame] = recorded.frames  # type: ignore[assignment]
    answer = recorded.answer
    begin = (run.paused or {}).get("frame", 0)
    said: dict[str, Any] = {}
    if begin and answered:
        step = answered[0]
        said = {"proposal": step.proposal, "comment": step.comment}
        async with sessions() as session:
            instead = await _do_as_told(session, run, step)
            await session.commit()
        if instead:
            # The recording goes on as if they had wanted all of them.
            frames, answer = frames[:begin], instead
            tell()
    speed = _speed(frames)
    status = "done"
    for index, frame in enumerate(frames[begin:], begin):
        await asyncio.sleep(min(frame["after"] / 1000, PAUSE) * speed)
        async with sessions() as session:
            step_is_new = frame["step"]["status"] == "working"
            if step_is_new and await session.scalar(
                select(AgentRun.stop_asked).where(AgentRun.id == run_id)
            ):
                status = "stopped"
                break
            values = dict(frame["step"])
            if answered and values["position"] == answered[0].position:
                values |= said
            await store_step(session, run_id, values)
            if values["status"] == "waiting":
                await _end(session, run_id, "waiting", paused={"frame": index + 1})
                await session.commit()
                return
            await session.commit()
        tell()
    async with sessions() as session:
        await _end(
            session, run_id, status,
            answer=answer if status == "done" else None,
            models=recorded.models,
            **{
                name: getattr(recorded, name)
                for name in ("input_tokens", "cached_tokens", "output_tokens", "milliseconds")
            },
            finished_at=func.now(),
        )  # fmt: skip
        await session.commit()


def _speed(frames: Sequence[Frame]) -> float:
    """What to multiply the pauses with, so that nobody has to watch for longer than
    WHOLE_RUN."""
    whole = sum(min(frame["after"] / 1000, PAUSE) for frame in frames)
    return min(WHOLE_RUN / whole, 1.0) if whole else 1.0


async def _end(session: AsyncSession, run_id: uuid.UUID, status: str, **values: Any) -> None:
    values = {"paused": None} | values
    await session.execute(
        update(AgentRun)
        .where(AgentRun.id == run_id)
        .values(status=status, updated_at=func.now(), **values)
        .execution_options(synchronize_session=False)
    )


async def _do_as_told(
    session: AsyncSession, run: AgentRun, step: AgentStep
) -> Mapping[str, Any] | None:
    """Save the jobs they ticked. Returns the answer to end with when that wasn't all of
    them, because then the recorded one would be wrong."""
    jobs: list[dict[str, Any]] = (step.proposal or {}).get("jobs", [])
    ticked = (step.proposal or {}).get("ticked")
    if step.status == "declined":
        return _answer("I've left your board as it is. Here they are again, if you'd like to look "
                       "at one of them.", jobs)  # fmt: skip
    kept = [job for job in jobs if ticked is None or job["id"] in ticked]
    for job in kept:
        await board.keep(
            session, run.user_id, job["id"], reason=job["note"], by_agent=True, run_id=run.id
        )
    if len(kept) == len(jobs):
        return None
    row = await session.get_one(AgentStep, (run.id, step.position))
    row.status, row.jobs = "done", [job["id"] for job in kept]
    row.title = "Saved 1 job" if len(kept) == 1 else f"Saved {len(kept)} jobs"
    return _answer(f"I've saved {len(kept)} of the {len(jobs)}, each with a note on why it could "
                   "suit you.", kept)  # fmt: skip


def _answer(text: str, jobs: Iterable[Mapping[str, Any]]) -> dict[str, Any]:
    notes = [{"job_id": job["id"], "text": job["note"], "by_model": True} for job in jobs]
    return {"text": text, "jobs": notes}
