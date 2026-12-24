"""The daily round: once a day for each person, at the hour they like, which is 7 unless they
change it. The first one comes as soon as they've said what they look for, whatever the hour.

It looks through the open jobs, reads the few that fit on paper, picks those worth their time
and says why. It's stored like a finished run of the agent, so every step is there to see and
people can ask about the jobs in the same chat.
"""

import time
import uuid
from collections.abc import Collection, Sequence
from dataclasses import asdict, dataclass
from datetime import UTC, date, datetime, timedelta
from datetime import time as time_of_day
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import ColumnElement, Date, Select, and_, cast, delete, func, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from careerpilot.agent.answer import JobNote
from careerpilot.agent.desk import Desk, open_desk
from careerpilot.agent.jobs import read_jobs
from careerpilot.agent.steps import Step, Steps
from careerpilot.core.config import Settings
from careerpilot.db.models import (
    AgentRun,
    AgentStep,
    Preferences,
    Profile,
    ProfileItem,
    ProfileSkill,
    ScoutedJob,
    Task,
)
from careerpilot.demo import DEMO_PERSON
from careerpilot.emails.daily import put_daily
from careerpilot.llm.router import Model, NoModelAvailable
from careerpilot.scout.candidates import Shortlist, shortlist
from careerpilot.scout.pick import Picked, pick, pick_by_rules
from careerpilot.tasks.errors import TaskError
from careerpilot.tasks.queue import enqueue

DAILY_ROUND = "daily_round"
GOAL = "Which new jobs are worth my time today?"
# After a night without the scheduler, a round at noon is better than none.
HOURS_OPEN = 5
# Someone who doesn't open the app and doesn't want emails has no use for a round.
SEEN_LATELY = timedelta(days=7)
# How long a round waits for someone with a new profile to say which jobs and places they want.
TIME_TO_SAY = timedelta(hours=1)
STAYS_NEWS = timedelta(days=1)
# Before boards are fetched, and after CVs that someone is waiting for.
PRIORITY = 5
# How often a round waits for a model, and how long, before our own rules pick.
PATIENT_TRIES, WORTH_WAITING = 2, timedelta(hours=1)


@dataclass(frozen=True)
class Round:
    run_id: uuid.UUID
    text: str
    notes: tuple[JobNote, ...]
    # Which of those jobs are new.
    new: frozenset[int]
    steps: tuple[Step, ...]


async def queue_rounds(
    session: AsyncSession, now: datetime | None = None, *, emails: bool = True
) -> int:
    """A round for everyone whose turn it is. `emails` is whether we can send any."""
    due = await session.execute(_due(now or datetime.now(UTC), emails=emails))
    return sum([await _queue(session, user_id, today) for user_id, today in due.all()])


async def _queue(session: AsyncSession, user_id: uuid.UUID, day: date) -> bool:
    payload = {"user_id": str(user_id), "day": day.isoformat()}
    key = _key(user_id, day)
    return await enqueue(session, DAILY_ROUND, payload, idempotency_key=key, priority=PRIORITY)


def _key(user_id: uuid.UUID, day: date) -> str:
    return f"{DAILY_ROUND}:{user_id}:{day}"


def _due(now: datetime, *, emails: bool) -> Select[uuid.UUID, date]:
    """Everyone whose hour it is and who hasn't had a round today, with the day it is there."""
    has_use_for_it = Profile.last_seen_at >= now - SEEN_LATELY
    if emails:
        has_use_for_it = or_(Preferences.digest_enabled, has_use_for_it)
    local = func.timezone(Preferences.timezone, now)
    hour, day = func.extract("hour", local), cast(local, Date)
    key = func.concat(DAILY_ROUND, ":", Preferences.user_id, ":", day)
    said_what = and_(
        func.cardinality(Preferences.job_titles) > 0, func.cardinality(Preferences.locations) > 0
    )
    its_hour = and_(
        hour >= Preferences.digest_hour,
        hour < Preferences.digest_hour + HOURS_OPEN,
        # Not while someone who has just saved their CV fills in the rest.
        or_(said_what, Profile.updated_at < now - TIME_TO_SAY),
    )
    return (
        select(Preferences.user_id, day)
        .join(Profile, Profile.user_id == Preferences.user_id)
        .where(
            # Nobody signs in as the person of the demo, but her page needs picks too.
            or_(Profile.email.is_not(None), Profile.user_id == DEMO_PERSON),
            or_(its_hour, and_(said_what, ~had_a_round())),
            has_use_for_it,
            or_(_has_any(ProfileSkill), _has_any(ProfileItem)),
            ~select(Task.id).where(Task.idempotency_key == key).exists(),
        )
        .order_by(Preferences.user_id)
    )


def had_a_round() -> ColumnElement[bool]:
    """Whether someone has ever had one, for a query over the preferences."""
    return (
        select(AgentRun.id)
        .where(AgentRun.user_id == Preferences.user_id, AgentRun.scheduled)
        .correlate(Preferences)
        .exists()
    )


def _has_any(table: type[ProfileSkill] | type[ProfileItem]) -> ColumnElement[bool]:
    return select(table.user_id).where(table.user_id == Profile.user_id).exists()


async def make_it_again(session: AsyncSession, user_id: uuid.UUID, day: date) -> bool:
    """Have the scheduler make a day's round once more, if it has made it. The caller commits."""
    if not await _is_there(session, user_id, day):
        return False
    for gone in (
        delete(AgentRun).where(AgentRun.id.in_(_made_on(user_id, day))),
        delete(Task).where(Task.idempotency_key == _key(user_id, day)),
    ):
        await session.execute(gone.execution_options(synchronize_session=False))
    return await _queue(session, user_id, day)


async def next_round(
    session: AsyncSession, user_id: uuid.UUID, now: datetime | None = None, *, emails: bool = True
) -> datetime | None:
    """When someone's next round begins. None when that's now, or in the next minute."""
    now = now or datetime.now(UTC)
    wants = await session.get_one(Preferences, user_id)
    zone = ZoneInfo(wants.timezone)
    here = now.astimezone(zone)
    task = await session.scalar(
        select(Task).where(Task.idempotency_key == _key(user_id, here.date()))
    )
    if task and task.status in ("queued", "running"):
        return task.run_after if task.run_after > now else None
    due = _due(now, emails=emails).where(Preferences.user_id == user_id)
    if task is None and (await session.execute(due)).first():
        return None
    day = here.date()
    if task or here.hour >= wants.digest_hour:
        day += timedelta(days=1)
    return datetime.combine(day, time_of_day(wants.digest_hour), zone)


async def last_round(session: AsyncSession, user_id: uuid.UUID) -> AgentRun | None:
    """The one for their Today page. After a day it's no news any more."""
    return await session.scalar(
        select(AgentRun)
        .where(
            AgentRun.user_id == user_id,
            AgentRun.scheduled,
            AgentRun.created_at > func.now() - STAYS_NEWS,
        )
        .order_by(AgentRun.created_at.desc())
        .limit(1)
    )


def picked_in(run: AgentRun | None) -> list[int]:
    """The jobs that a round picked, the best first."""
    return [note["job_id"] for note in run.answer["jobs"]] if run and run.answer else []


async def make_round(
    sessions: async_sessionmaker[AsyncSession],
    settings: Settings,
    user_id: uuid.UUID,
    day: date,
    *,
    attempt: int = 1,
    models: tuple[Model, ...] | None = None,
) -> Round | None:
    """None when there's no profile to compare jobs with, or when the round is there already.
    Raises TaskError when it's worth waiting for a model."""
    async with sessions() as session:
        if await session.get(Profile, user_id) is None or await _is_there(session, user_id, day):
            return None
    started = time.monotonic()
    steps = Steps()
    desk = await open_desk(sessions, settings, user_id, steps)
    if desk.viewer.matcher is None:
        return None
    async with steps.working("search_jobs", "Looking through the open jobs", "") as step:
        async with sessions() as session:
            found = await shortlist(session, user_id)
        step.title, step.status = f"Looked through {found.looked_through:,} open jobs", "done"
        step.found, step.jobs = _in_words(found), list(found.ids)
    picked = await read_and_pick(desk, found, attempt, models) if found.ids else Picked(())
    new = frozenset(note.job_id for note in picked.notes if note.new)
    made = Round(
        uuid.uuid4(),
        text=sum_up(len(new), len(picked.notes) - len(new)),
        notes=picked.notes,
        new=new,
        steps=tuple(steps.all),
    )
    async with sessions() as session:
        await _store(session, desk, made, round((time.monotonic() - started) * 1000))
        await remember(session, user_id, found.ids, {note.job_id for note in picked.notes})
        await put_daily(
            session,
            settings,
            desk.viewer,
            day,
            text=made.text,
            notes=made.notes,
            chat_id=made.run_id,
        )
        await session.commit()
    return made


async def read_and_pick(
    desk: Desk, found: Shortlist, attempt: int, models: tuple[Model, ...] | None
) -> Picked:
    """Raises TaskError while it's worth waiting for a model. After that our own rules pick."""
    steps = desk.steps
    count = "1 ad" if len(found.ids) == 1 else f"{len(found.ids)} ads"
    async with (
        desk.sessions() as session,
        steps.working("read_jobs", "Reading them", f"Read {count}") as step,
    ):
        rows = await read_jobs(session, desk.viewer, found.ids)
        step.jobs = desk.read = desk.saw(rows)
    async with steps.working("pick_jobs", "Picking the best", "") as step:
        try:
            async with desk.sessions() as session:
                picked = await pick(session, desk, rows, found.new, models)
        except NoModelAvailable as exc:
            wait = exc.retry_at - datetime.now(UTC) if exc.retry_at else None
            if wait and wait <= WORTH_WAITING and attempt <= PATIENT_TRIES:
                raise TaskError("Every model is busy.", retry_at=exc.retry_at) from exc
            picked = pick_by_rules(desk, rows, found.new)
            step.found = "Every model was busy, so our own rules picked."
        step.jobs = [note.job_id for note in picked.notes]
        step.title = f"Picked {len(step.jobs)} for you" if step.jobs else "Picked none this time"
        step.status = "done"
    if picked.asked:
        steps.answered(picked.asked)
        step.asked = picked.asked
        step.milliseconds = max(step.milliseconds - picked.asked.milliseconds, 0)
    return picked


def _in_words(found: Shortlist) -> str:
    count, new = len(found.ids), len(found.new)
    if not count:
        return "Nothing that you haven't seen fits well"
    if count == 1:
        return f"1 could fit, and it's {'new' if new else 'been open for a while'}"
    return f"{count} could fit, {'all' if new == count else new or 'none'} of them new"


def sum_up(new: int, older: int) -> str:
    """What came of a round, in one sentence."""
    if not new and not older:
        return "Nothing new fits you today."
    if not new:
        if older == 1:
            return "Nothing new, but 1 job that has been open for a while fits you."
        return f"Nothing new, but {older} jobs that have been open for a while fit you."
    said = "1 new job fits you" if new == 1 else f"{new} new jobs fit you"
    if not older:
        return f"{said}."
    return f"{said}, and {older} that {'has' if older == 1 else 'have'} been open for a while."


# What's stored


def _made_on(user_id: uuid.UUID, day: date) -> Select[uuid.UUID]:
    made = cast(func.timezone(Preferences.timezone, AgentRun.created_at), Date)
    return (
        select(AgentRun.id)
        .join(Preferences, Preferences.user_id == AgentRun.user_id)
        .where(AgentRun.user_id == user_id, AgentRun.scheduled, made == day)
    )


async def _is_there(session: AsyncSession, user_id: uuid.UUID, day: date) -> bool:
    return bool(await session.scalar(_made_on(user_id, day).limit(1)))


async def _store(session: AsyncSession, desk: Desk, made: Round, milliseconds: int) -> None:
    answers = desk.steps.answers
    values: dict[str, Any] = {
        "id": made.run_id,
        "user_id": desk.user_id,
        "chat_id": made.run_id,
        "scheduled": True,
        "goal": GOAL,
        "status": "done",
        "answer": {"text": made.text, "jobs": [asdict(note) for note in made.notes]},
        "models": list(dict.fromkeys(answer.model for answer in answers)),
        "input_tokens": sum(answer.input_tokens for answer in answers),
        "output_tokens": sum(answer.output_tokens for answer in answers),
        "milliseconds": milliseconds,
        "finished_at": func.now(),
    }
    session.add(AgentRun(**values))
    await session.flush()
    session.add_all(AgentStep(run_id=made.run_id, **asdict(step)) for step in made.steps)


async def remember(
    session: AsyncSession, user_id: uuid.UUID, looked_at: Sequence[int], picked: Collection[int]
) -> None:
    """So that a job comes up once, and one that others are better than doesn't come up every
    day."""
    if not looked_at:
        return
    statement = insert(ScoutedJob).values(
        [
            {
                "user_id": user_id,
                "job_id": job_id,
                "picked_at": func.now() if job_id in picked else None,
            }
            for job_id in looked_at
        ]
    )
    await session.execute(
        statement.on_conflict_do_update(
            index_elements=["user_id", "job_id"],
            set_={
                "looks": ScoutedJob.looks + 1,
                "picked_at": func.coalesce(ScoutedJob.picked_at, statement.excluded.picked_at),
                "updated_at": func.now(),
            },
        )
    )
