"""What models do for the demo ahead of time: the agent's runs and a letter to play back, and
Mira's matches in words. So nobody who looks around has to wait for a model, or uses up what
others need.

It's one thing at a time, a few minutes apart, and it goes on until there's nothing left to do
that day. When no model is free, the rest waits until one is.
"""

from collections.abc import Collection
from dataclasses import asdict, dataclass, field, replace
from datetime import UTC, datetime, time, timedelta
from typing import Any, Self

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from careerpilot.core.config import Settings
from careerpilot.db.models import Application, DemoRun, Job, MatchExplanation
from careerpilot.demo import DEMO_PERSON
from careerpilot.demo.letter import is_due, record_letter
from careerpilot.demo.reel import Goal, NotKept, goals_to_record, record
from careerpilot.demo.stage import HER_HOUR, LETTER_VERSION, ZONE
from careerpilot.jobs.search import JobRow, read_viewer, select_jobs
from careerpilot.llm.router import NoModelAvailable
from careerpilot.matching import explain
from careerpilot.profile.store import read_parts
from careerpilot.scout.candidates import shortlist
from careerpilot.scout.round import last_round, picked_in
from careerpilot.tasks.queue import enqueue

DEMO_AHEAD = "demo_ahead"
# After everything that a person waits for.
PRIORITY = -1
APART = timedelta(minutes=3)
# When no model says when it's free again.
LATER = timedelta(minutes=30)
# A recording that couldn't be kept is tried again, but not all day.
MOST_RUNS = 8
MOST_THINGS = 60
# How many of the best jobs that aren't on her board get their match in words too.
BEST = 8


@dataclass(frozen=True)
class Turn:
    """How far a day's work is."""

    day: str
    # After a deployment that changed the story or the letter, the turns begin anew.
    story: str = LETTER_VERSION
    number: int = 0
    runs: int = 0
    # Jobs whose match no model could put in words.
    skip: list[int] = field(default_factory=list)
    # Why recordings weren't kept, for whoever looks after the app.
    not_kept: list[str] = field(default_factory=list)

    @classmethod
    def of(cls, payload: dict[str, Any]) -> Self:
        return cls(**payload)


async def begin(session: AsyncSession, now: datetime | None = None) -> None:
    """Queue the day's first turn. In the morning that's after her daily round, because what
    it picks should be in words as well. The caller commits."""
    here = (now or datetime.now(UTC)).astimezone(ZONE)
    after_round = datetime.combine(here.date(), time(HER_HOUR, 30), ZONE)
    await _queue(session, Turn(here.date().isoformat()), max(here, after_round))


async def _queue(session: AsyncSession, turn: Turn, run_after: datetime) -> None:
    await enqueue(
        session,
        DEMO_AHEAD,
        asdict(turn),
        idempotency_key=f"{DEMO_AHEAD}:{turn.day}:{LETTER_VERSION}:{turn.number}",
        run_after=run_after,
        priority=PRIORITY,
    )


async def take_turn(
    sessions: async_sessionmaker[AsyncSession], settings: Settings, turn: Turn
) -> None:
    """Do one thing, and queue the next turn while there may be more."""
    now = datetime.now(UTC)
    over = turn.day != now.astimezone(ZONE).date().isoformat() or turn.story != LETTER_VERSION
    if over or turn.number >= MOST_THINGS:
        return
    # None is the letter.
    to_record: list[Goal | None] = []
    if turn.runs < MOST_RUNS:
        async with sessions() as session:
            to_record += [None] if await is_due(session, now) else []
            to_record += await goals_to_record(session, now)
    wait_until = now + APART
    done = replace(turn, number=turn.number + 1)
    try:
        if to_record:
            done = replace(done, runs=turn.runs + 1)
            if goal := to_record[turn.runs % len(to_record)]:
                await record(sessions, settings, goal)
            else:
                await record_letter(sessions, settings)
        elif not await _put_in_words(sessions, settings, turn.skip):
            return
    except NotKept as exc:
        done = replace(done, not_kept=[*turn.not_kept, str(exc)])
        wait_until = max(wait_until, exc.retry_at or wait_until)
    except NoModelAvailable as exc:
        wait_until = max(wait_until, exc.retry_at or now + LATER)
    except _NoWords as exc:
        done = replace(done, skip=[*turn.skip, exc.job_id])
    async with sessions() as session:
        await _queue(session, done, wait_until)
        await session.commit()


class _NoWords(Exception):
    def __init__(self, job_id: int) -> None:
        super().__init__(job_id)
        self.job_id = job_id


async def _put_in_words(
    sessions: async_sessionmaker[AsyncSession], settings: Settings, skip: Collection[int]
) -> bool:
    """Explain the first match that isn't yet. Returns False when they all are."""
    async with sessions() as session:
        viewer = await read_viewer(session, DEMO_PERSON)
        if viewer.matcher is None:
            return False
        wanted = [job_id for job_id in await _on_her_pages(session) if job_id not in skip]
        person, parts = viewer.matcher.person, await read_parts(session, DEMO_PERSON)
        rows = [
            JobRow(*row)
            for row in await session.execute(select_jobs(DEMO_PERSON).where(Job.id.in_(wanted)))
        ]
        sources = {
            row.job.id: explain.read_sources(row.job, row.found, person, parts)
            for row in rows
            if row.found
        }
        there = {
            row.job_id: row.source
            for row in await session.scalars(
                select(MatchExplanation).where(MatchExplanation.user_id == DEMO_PERSON)
            )
        }
        for job_id in wanted:
            if job_id not in sources or there.get(job_id) == sources[job_id].hash:
                continue
            try:
                await explain.explain(
                    session, settings, DEMO_PERSON, job_id, person, sources[job_id]
                )
            except explain.NothingToSay as exc:
                raise _NoWords(job_id) from exc
            return True
    return False


async def _on_her_pages(session: AsyncSession) -> list[int]:
    """The jobs that a visitor is likely to look at, those on the board first."""
    on_board = await session.scalars(
        select(Application.job_id)
        .where(Application.user_id == DEMO_PERSON)
        .order_by(Application.moved_at.desc())
    )
    picked = picked_in(await last_round(session, DEMO_PERSON))
    recorded = [
        job["job_id"]
        for answer in await session.scalars(select(DemoRun.answer).order_by(DemoRun.goal))
        for job in answer["jobs"]
    ]
    best = (await shortlist(session, DEMO_PERSON, most=BEST)).ids
    return list(dict.fromkeys([*on_board, *picked, *recorded, *best]))
