"""Keeping runs: who may start one, what it has done so far, and how it ended.

A run works in a task of its own and stores every step as it happens. A page that lost its
connection reads the same run from the database, and so does another device.
"""

import asyncio
import importlib
import logging
import time
import uuid
from collections.abc import AsyncIterator, Sequence
from dataclasses import asdict
from datetime import UTC, datetime, timedelta
from typing import Any, Self

import anyio
from sqlalchemy import and_, delete, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from careerpilot.agent.steps import ModelAnswer, Step, Steps
from careerpilot.core.config import Settings
from careerpilot.db.models import AgentRun, AgentStep
from careerpilot.db.usage import give_back, use_one

log = logging.getLogger(__name__)

# A run at work stores something more often than this. One that has been quiet for longer
# ended with the server it ran on.
QUIET = timedelta(minutes=3)


class NoSuchRun(Exception):
    """There's none with this ID, or it's someone else's."""


class StillWorking(Exception):
    """The person's agent is busy with another goal."""


class WaitsForAnswer(Exception):
    """The last run in this chat has asked for a yes or no."""


class NothingToAnswer(Exception):
    """The run isn't waiting for a yes or no, or not about this step."""


class LimitReached(Exception):
    """That was the last run for today."""


async def begin(
    session: AsyncSession, user_id: uuid.UUID, goal: str, chat_id: uuid.UUID | None = None
) -> uuid.UUID:
    """A new run, in a new chat or after the last one in `chat_id`. Commits."""
    await _only_one_at_work(session, user_id)
    if chat_id is not None:
        last = await session.scalar(
            select(AgentRun.status)
            .where(AgentRun.user_id == user_id, AgentRun.chat_id == chat_id)
            .order_by(AgentRun.created_at.desc())
            .limit(1)
        )
        if last is None:
            raise NoSuchRun
        if last == "waiting":
            raise WaitsForAnswer
    if not await use_one(session, user_id, "run_agent"):
        raise LimitReached
    run_id = uuid.uuid4()
    session.add(AgentRun(id=run_id, user_id=user_id, chat_id=chat_id or run_id, goal=goal))
    await session.commit()
    return run_id


async def _only_one_at_work(session: AsyncSession, user_id: uuid.UUID) -> None:
    """Models are shared, so each person has one run at work. Holds a lock until the commit,
    because two clicks at once would start two."""
    await session.execute(select(func.pg_advisory_xact_lock(func.hashtext(f"agent {user_id}"))))
    await end_quiet_runs(session, user_id)
    at_work = select(AgentRun.id).where(AgentRun.user_id == user_id, AgentRun.status == "working")
    if await session.scalar(at_work.limit(1)):
        raise StillWorking


async def reply(
    session: AsyncSession,
    user_id: uuid.UUID,
    run_id: uuid.UUID,
    position: int,
    *,
    approved: bool,
    jobs: Sequence[int] | None = None,
    comment: str | None = None,
) -> bool:
    """Take the person's yes or no to a step. Returns whether the run can go on now, which it
    can't while another step waits. Commits."""
    await _only_one_at_work(session, user_id)
    run = await session.scalar(
        select(AgentRun).where(AgentRun.id == run_id, AgentRun.user_id == user_id).with_for_update()
    )
    if run is None:
        raise NoSuchRun
    waiting = {step.position: step for step in await _steps_of(session, run_id, "waiting")}
    step = waiting.pop(position, None)
    if run.status != "waiting" or step is None:
        raise NothingToAnswer
    if approved and jobs is not None and step.proposal and "jobs" in step.proposal:
        ticked = [job["id"] for job in step.proposal["jobs"] if job["id"] in jobs]
        step.proposal = {**step.proposal, "ticked": ticked}
        # Saving none of them is a no.
        approved = bool(ticked)
    step.status = "approved" if approved else "declined"
    step.comment = comment
    if not waiting:
        run.status = "working"
    run.updated_at = func.now()
    await session.commit()
    return not waiting


async def ask_to_stop(session: AsyncSession, user_id: uuid.UUID, run_id: uuid.UUID) -> None:
    """A run stops before its next question to a model. One that waits stops now. Commits."""
    run = await session.scalar(
        select(AgentRun).where(AgentRun.id == run_id, AgentRun.user_id == user_id).with_for_update()
    )
    if run is None:
        raise NoSuchRun
    if run.status == "working":
        run.stop_asked = True
    elif run.status == "waiting":
        for step in await _steps_of(session, run_id, "waiting"):
            step.status = "declined"
        run.status, run.paused, run.finished_at = "stopped", None, func.now()
    await session.commit()


async def end_quiet_runs(session: AsyncSession, user_id: uuid.UUID) -> None:
    """Call a run that nobody works on any more what it is."""
    quiet = and_(
        AgentRun.user_id == user_id,
        AgentRun.status == "working",
        AgentRun.updated_at < datetime.now(UTC) - QUIET,
    )
    ids = select(AgentRun.id).where(quiet).scalar_subquery()
    await session.execute(
        update(AgentStep)
        .where(AgentStep.run_id.in_(ids), AgentStep.status.in_(("working", "approved")))
        .values(status="failed")
        .execution_options(synchronize_session=False)
    )
    await session.execute(
        update(AgentRun)
        .where(quiet)
        .values(status="failed", paused=None, finished_at=func.now())
        .execution_options(synchronize_session=False)
    )


async def delete_chat(session: AsyncSession, user_id: uuid.UUID, chat_id: uuid.UUID) -> None:
    """Commits. Jobs that the agent saved stay saved."""
    await end_quiet_runs(session, user_id)
    mine = and_(AgentRun.user_id == user_id, AgentRun.chat_id == chat_id)
    if "working" in await session.scalars(select(AgentRun.status).where(mine)):
        raise StillWorking
    await session.execute(delete(AgentRun).where(mine))
    await session.commit()


async def _steps_of(session: AsyncSession, run_id: uuid.UUID, *statuses: str) -> list[AgentStep]:
    query = select(AgentStep).where(AgentStep.run_id == run_id).order_by(AgentStep.position)
    if statuses:
        query = query.where(AgentStep.status.in_(statuses))
    return list(await session.scalars(query))


# At work


class LiveRun:
    """A run at work, for the request that started it.

    Whoever leaves this block waits until the run is over. A serverless function stops with
    its last request, and someone who closes the page still wants the answer later.
    """

    def __init__(
        self, sessions: async_sessionmaker[AsyncSession], settings: Settings, run_id: uuid.UUID
    ) -> None:
        self.id = run_id
        self._sessions, self._settings = sessions, settings
        self._changed = asyncio.Event()
        self._task: asyncio.Task[None] | None = None

    async def __aenter__(self) -> Self:
        work = _work(self._sessions, self._settings, self.id, self._changed.set)
        self._task = asyncio.create_task(work)
        self._task.add_done_callback(lambda _: self._changed.set())
        return self

    async def __aexit__(self, *_: object) -> None:
        assert self._task is not None
        with anyio.CancelScope(shield=True):
            await self._task

    async def changes(self) -> AsyncIterator[None]:
        """Once now, and then whenever something changed, up to the last change."""
        assert self._task is not None
        while True:
            over = self._task.done()
            self._changed.clear()
            yield
            if over:
                return
            await self._changed.wait()


async def _work(
    sessions: async_sessionmaker[AsyncSession], settings: Settings, run_id: uuid.UUID, tell: Any
) -> None:
    """Start a run, or go on with one that the person has answered."""
    # The agent's library takes a second or two to load, and nothing else here needs it. In a
    # thread, so the page can show that the run has begun.
    await asyncio.to_thread(importlib.import_module, "careerpilot.agent.run")
    from careerpilot.agent.desk import open_desk
    from careerpilot.agent.run import Reply, pursue

    started = time.monotonic()
    steps = Steps()
    try:
        async with sessions() as session:
            run = await session.get_one(AgentRun, run_id)
            rows = await _steps_of(session, run_id)

        async def store(step: Step) -> None:
            async with sessions() as session:
                await _store_step(session, run_id, step)
                await session.commit()
            tell()

        async def stop_asked() -> bool:
            async with sessions() as session:
                asked = select(AgentRun.stop_asked).where(AgentRun.id == run_id)
                return bool(await session.scalar(asked))

        steps = Steps(
            store,
            earlier=[_step(row) for row in rows],
            questions=(run.paused or {}).get("questions", 0),
            tokens=run.input_tokens + run.output_tokens,
        )
        desk = await open_desk(sessions, run.user_id, steps, run_id)
        outcome = await pursue(
            desk,
            settings,
            run.goal,
            earlier=await _earlier(sessions, desk, run),
            paused=run.paused,
            replies=[
                Reply(
                    step.call_id,
                    yes=step.status == "approved",
                    jobs=(step.proposal or {}).get("ticked"),
                    comment=step.comment,
                )
                for step in steps.all
                if step.call_id and step.status in ("approved", "declined")
            ],
            stop_asked=stop_asked,
        )
        answer = outcome.answer
        values: dict[str, Any] = {
            "status": outcome.status,
            "answer": {
                "text": answer.text,
                "jobs": [asdict(note) for note in answer.jobs],
            }
            if answer
            else None,
            "cut_short": outcome.cut_short,
            "retry_at": outcome.retry_at,
            "paused": outcome.paused,
        }
        nothing_done = (
            outcome.cut_short in ("models_busy", "models_missing") and not steps.questions
        )
        if answer and answer.dropped:
            log.info("Left %d sentences out of an answer", len(answer.dropped))
    except Exception:
        log.exception("Run %s broke off", run_id)
        values = {"status": "failed", "paused": None}
        nothing_done = not steps.questions
    async with sessions() as session:
        if values["status"] != "waiting":
            values["finished_at"] = func.now()
        await session.execute(
            update(AgentStep)
            .where(AgentStep.run_id == run_id, AgentStep.status.in_(("working", "approved")))
            .values(status="failed")
            .execution_options(synchronize_session=False)
        )
        run = await session.get(AgentRun, run_id)
        if run is None:
            # Deleted along with everything else of the person's.
            return
        await session.execute(
            update(AgentRun)
            .where(AgentRun.id == run_id)
            .values(
                **values,
                models=list(dict.fromkeys([*run.models, *(each.model for each in steps.answers)])),
                input_tokens=AgentRun.input_tokens
                + sum(each.input_tokens for each in steps.answers),
                cached_tokens=AgentRun.cached_tokens
                + sum(each.cached_tokens for each in steps.answers),
                output_tokens=AgentRun.output_tokens
                + sum(each.output_tokens for each in steps.answers),
                milliseconds=AgentRun.milliseconds + round((time.monotonic() - started) * 1000),
                updated_at=func.now(),
            )
            .execution_options(synchronize_session=False)
        )
        if nothing_done:
            await give_back(session, run.user_id, "run_agent")
        await session.commit()


async def _store_step(session: AsyncSession, run_id: uuid.UUID, step: Step) -> None:
    values = asdict(step)
    await session.execute(
        insert(AgentStep)
        .values(run_id=run_id, **values)
        .on_conflict_do_update(
            index_elements=["run_id", "position"], set_=values | {"updated_at": func.now()}
        )
    )
    await session.execute(
        update(AgentRun)
        .where(AgentRun.id == run_id)
        .values(updated_at=func.now())
        .execution_options(synchronize_session=False)
    )


def _step(row: AgentStep) -> Step:
    values = {name: getattr(row, name) for name in Step.__dataclass_fields__}
    if row.asked:
        values["asked"] = ModelAnswer(**row.asked)
    return Step(**values)


async def _earlier(sessions: async_sessionmaker[AsyncSession], desk: Any, run: AgentRun) -> Any:
    """The answer before this one in the same chat, for questions like "why the second?"."""
    from careerpilot.agent.jobs import read_jobs
    from careerpilot.agent.run import Earlier

    if run.chat_id == run.id:
        return None
    async with sessions() as session:
        before = await session.scalar(
            select(AgentRun)
            .where(
                AgentRun.chat_id == run.chat_id,
                AgentRun.created_at < run.created_at,
                AgentRun.answer.is_not(None),
            )
            .order_by(AgentRun.created_at.desc())
            .limit(1)
        )
        if before is None or before.answer is None:
            return None
        said = {job["job_id"]: job["text"] for job in before.answer["jobs"]}
        rows = await read_jobs(session, desk.viewer, said)
    desk.earlier = frozenset(desk.saw(rows))
    lines = [
        f"#{row.job.id} {row.job.title} at {row.job.company_name}: {said[row.job.id]}"
        for row in rows
    ]
    return Earlier(before.goal, "\n".join([before.answer["text"], *lines]))
