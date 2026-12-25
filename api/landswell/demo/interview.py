"""Mira's next interview in the demo: likely questions in a model's words, and answers that she
has practised, with what a model said about them.

Models do that once, the way they do it for everyone, and it's kept. The rest is made by our own
rules each time the stage is set, so there's a preparation to look at whether or not a model has
had a part in it.
"""

import uuid
from collections.abc import Mapping, Sequence
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

from sqlalchemy import delete, func
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from landswell.core.config import Settings
from landswell.db.models import (
    Application,
    DemoRun,
    InterviewPrep,
    InterviewQuestion,
    InterviewTry,
    Job,
)
from landswell.demo import DEMO_PERSON, NotKept
from landswell.demo.days import ZONE, moment
from landswell.demo.story import BOARD, VANS, Rehearsed, Try
from landswell.demo.versions import INTERVIEW_VERSION
from landswell.demo.visitors import application_for, own_copy
from landswell.interviews import store
from landswell.interviews.coach import Feedback, coach
from landswell.interviews.practice import look_over
from landswell.interviews.speech import NothingHeard, hear
from landswell.interviews.topics import Asked, outline_of
from landswell.interviews.wording import can_be_worded, word_them
from landswell.letters.sources import BothSides
from landswell.sources.text import fold

FOR = VANS.company
GOAL = f"The interview at {FOR}"
# The ad and her profile stay the same, so it only gets old when the instructions do. This is for
# what they don't say, such as another version of the model.
GETS_OLD = timedelta(days=30)
# How much of what a machine reads out has to come back in writing.
HEARD_WELL = 0.85


# Recording


async def is_due(session: AsyncSession, now: datetime | None = None) -> bool:
    kept = await session.get(DemoRun, GOAL)
    old = (now or datetime.now(UTC)) - GETS_OLD
    return kept is None or kept.story != INTERVIEW_VERSION or kept.made_at < old


async def record_interview(sessions: async_sessionmaker[AsyncSession], settings: Settings) -> None:
    """Have the questions worded and her answers looked at, and put that on her board. Raises
    NotKept when it can't be shown, and NoModelAvailable. Then the one before stays."""
    started = datetime.now(UTC)
    async with own_copy(sessions) as user_id, sessions() as session:
        application = await application_for(session, user_id, FOR)
        if application is None:
            raise NotKept(f"She has nothing on her board for {FOR}.")
        # From the beginning, or what she has done something with would keep its old words.
        await _forget(session, application.id)
        _, sides = await store.choose(session, application)
        plain = [store.as_asked(row) for row in await store.questions_of(session, application.id)]
        worded = await word_them(session, settings, plain, sides, user_id=user_id)
        said_better = sum(old != new for old, new in zip(plain, worded.asked, strict=True))
        if worded.made_by is None or said_better * 2 < sum(map(can_be_worded, plain)):
            raise NotKept(f"Only {said_better} in other words. {' / '.join(worded.turned_down)}")
        tries: list[dict[str, Any]] = []
        made_by = [worded.made_by]
        for rehearsed in BOARD[VANS].rehearsed:
            if (at := _meant(plain, rehearsed)) is None:
                continue
            asked = worded.asked[at]
            for each in rehearsed.tries:
                seconds = None
                if each.spoken:
                    seconds = await _heard(session, settings, each, asked, sides, user_id)
                said = await _said_about(
                    session, settings, each.text, asked, sides, seconds, user_id=user_id
                )
                if said.made_by is None:
                    raise NotKept(f"Nothing to say. {' / '.join(said.turned_down)}")
                made_by.append(said.made_by)
                tries.append(
                    {"answer": each.text, "asked": asked.question, "seconds": seconds}
                    | _as_json(said)
                )
    took = datetime.now(UTC) - started
    values = {
        "frames": [],
        "story": INTERVIEW_VERSION,
        "answer": {
            "text": "",
            "jobs": [],
            "questions": [
                {
                    "topic": old.topic, "plain": old.question,
                    "question": new.question, "then_ask": new.then_ask,
                }
                for old, new in zip(plain, worded.asked, strict=True)
                if old != new
            ],
            "tries": tries,
        },
        "models": list(dict.fromkeys(made_by)),
        "milliseconds": round(took.total_seconds() * 1000),
    }  # fmt: skip
    async with sessions() as session:
        await session.execute(
            insert(DemoRun)
            .values(goal=GOAL, **values)
            .on_conflict_do_update(index_elements=["goal"], set_=values | {"made_at": func.now()})
        )
        if application := await application_for(session, DEMO_PERSON, FOR):
            today = datetime.now(ZONE).date()
            await put_ready(session, application, BOARD[VANS].rehearsed, today)
        await session.commit()


async def _heard(
    session: AsyncSession,
    settings: Settings,
    each: Try,
    asked: Asked,
    sides: BothSides,
    user_id: uuid.UUID,
) -> int:
    """How long it takes to say. A machine reads the answer out, and the model that writes down
    what people say has to understand that much."""
    recording = Path(__file__).with_name(each.spoken or "").read_bytes()
    try:
        found = await hear(session, settings, recording, asked, sides.grounds, user_id=user_id)
    except NothingHeard as exc:
        raise NotKept("It heard nothing in the recording.") from exc
    words = fold(each.text).split()
    heard = set(fold(found.text).split())
    if sum(word in heard for word in words) < HEARD_WELL * len(words):
        raise NotKept(f"It heard: {found.text}")
    return found.seconds


async def _said_about(
    session: AsyncSession,
    settings: Settings | None,
    answer: str,
    asked: Asked,
    sides: BothSides,
    seconds: int | None,
    *,
    user_id: uuid.UUID,
) -> Feedback:
    """What people get told after an answer. Without `settings`, only what our rules say."""
    outline, grounds = outline_of(asked, sides), sides.grounds
    remarks = look_over(answer, asked, outline, grounds, seconds)
    if settings is None:
        return Feedback(remarks, asked.then_ask)
    return await coach(session, settings, answer, asked, outline, grounds, remarks, user_id=user_id)


def _as_json(said: Feedback) -> dict[str, Any]:
    return {"remarks": said.as_json(), "made_by": said.made_by}


# On her board


async def put_ready(
    session: AsyncSession, application: Application, rehearsed: Sequence[Rehearsed], today: date
) -> None:
    """The questions for her next interview, and what she has done with them so far. The caller
    commits."""
    await _forget(session, application.id)
    _, sides = await store.choose(session, application)
    rows = await store.questions_of(session, application.id)
    plain = [store.as_asked(row) for row in rows]
    kept = await _put_words(session, application, rows)
    recorded = {each["answer"]: each for each in kept["tries"]} if kept else {}
    for each in rehearsed:
        at = _meant(plain, each)
        if at is None:
            row = await store.add_question(
                session, application, each.says, for_them=each.topic == "for_them"
            )
        else:
            row = rows[at]
        row.notes, row.asked, row.ready = each.notes, each.asked, row.ready or each.ready
        for told in each.tries:
            said = recorded.get(told.text)
            if said is None:
                asked = store.as_asked(row)
                found = await _said_about(
                    session, None, told.text, asked, sides, None, user_id=application.user_id
                )
                said = {"asked": asked.question, "seconds": None} | _as_json(found)
            session.add(
                InterviewTry(
                    question_id=row.id,
                    asked=said["asked"],
                    answer=told.text,
                    seconds=said["seconds"],
                    remarks=said["remarks"],
                    made_by=said["made_by"],
                    created_at=moment(today, told.days, told.at),
                )
            )
    await session.flush()


async def put_words(session: AsyncSession, application: Application) -> None:
    """For a visitor who puts the questions together again. The caller commits."""
    job = await session.get_one(Job, application.job_id)
    if job.added_by == DEMO_PERSON and job.company_name == FOR:
        rows = await store.questions_of(session, application.id)
        await _put_words(session, application, rows)


async def _put_words(
    session: AsyncSession, application: Application, rows: Sequence[InterviewQuestion]
) -> Mapping[str, Any] | None:
    """The questions as the model said them, if there's a recording that fits the story."""
    kept = await session.get(DemoRun, GOAL)
    if kept is None or kept.story != INTERVIEW_VERSION:
        return None
    better = {(each["topic"], each["plain"]): each for each in kept.answer["questions"]}
    for row in rows:
        if said := better.get((row.topic, row.question)):
            row.question, row.then_ask = said["question"], said["then_ask"]
    prep = await session.get_one(InterviewPrep, application.id)
    prep.made_by = kept.models[0]
    await session.flush()
    return kept.answer


async def _forget(session: AsyncSession, application_id: uuid.UUID) -> None:
    for table in (InterviewQuestion, InterviewPrep):
        gone = delete(table).where(table.application_id == application_id)
        await session.execute(gone.execution_options(synchronize_session="fetch"))


def _meant(plain: Sequence[Asked], each: Rehearsed) -> int | None:
    """Which question of our rules it is. None for one of her own."""
    says = fold(each.says)
    return next(
        (
            at
            for at, asked in enumerate(plain)
            if asked.topic == each.topic and says in fold(asked.question)
        ),
        None,
    )
