"""What someone has for the interviews of an application: the questions, their notes on them, and
the answers they've practised.

The rules choose the questions within a moment, and a model words them for this job in a few
seconds more. It's the same whether someone opens the page or adds an interview, which lets the
scheduler get everything ready before they look.
"""

import logging
import uuid
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any, Literal

from sqlalchemy import Select, delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from landswell.applications import board
from landswell.attachments import service as attachments
from landswell.attachments.advice import to_take_along
from landswell.core.config import Settings
from landswell.db.models import (
    Application,
    Attachment,
    InterviewPrep,
    InterviewQuestion,
    InterviewTry,
    Job,
)
from landswell.db.usage import give_back, use_one
from landswell.interviews import planned
from landswell.interviews.asking import CHOSEN, questions_for_them
from landswell.interviews.topics import (
    Asked,
    Focus,
    Point,
    Topic,
    focus_of,
    likely_questions,
    order_for,
    outline_of,
)
from landswell.interviews.wording import word_them
from landswell.letters.questions import ALIKE, alike, only_they_know
from landswell.letters.sources import BothSides, read_both_sides
from landswell.letters.store import LimitReached, earlier_answers, names_company
from landswell.letters.text import as_people_say
from landswell.llm.grounding import Line
from landswell.llm.own import routes_for
from landswell.llm.router import NoModelAvailable
from landswell.tasks.queue import enqueue

log = logging.getLogger(__name__)

# The task that gets it ready before anyone looks.
PREPARE = "prepare_interview"
# Getting ready takes less time than this. What has been quiet for longer ended with the server
# it ran on.
QUIET = timedelta(minutes=2)
# How long someone who has the page open waits for a model, and how long the scheduler does.
SECONDS, SECONDS_BEHIND = 20.0, 35.0
MAX_QUESTIONS = 60
# Two questions with so much in common are the same one.
SAME = 0.65
# Of one question. The oldest ones go.
MAX_TRIES = 12
# Questions that other employers have asked.
MOST_FROM_ELSEWHERE = 4

Problem = Literal["models_busy", "models_missing", "broke_off"]
# "Tell us about yourself" is one question, however a model words it.
Key = tuple[str, str]


class NoSuchQuestion(Exception):
    """There's none with this ID, or it's someone else's."""


class NoSuchTry(Exception):
    """There's none with this ID, or it's someone else's."""


class StillPreparing(Exception):
    """The questions are being put together."""


class TooManyQuestions(Exception):
    """One application has room for MAX_QUESTIONS."""


# Reading


@dataclass(frozen=True)
class Said:
    """What someone wrote down for another employer."""

    text: str
    company: str


@dataclass(frozen=True)
class Preparation:
    prep: InterviewPrep | None
    focus: Focus | None
    sides: BothSides
    # In the order that fits the next talk.
    questions: Sequence[InterviewQuestion] = ()
    for_them: Sequence[InterviewQuestion] = ()
    tries: Mapping[uuid.UUID, Sequence[InterviewTry]] = field(default_factory=dict)
    # What helped with the same question before.
    notes: Mapping[Key, Said] = field(default_factory=dict)
    answers: Mapping[str, Said] = field(default_factory=dict)
    # Their documents, for the next talk if it's in person.
    along: Sequence[Attachment] | None = None

    @property
    def status(self) -> Literal["none", "writing", "ready"]:
        if self.prep and _is_busy(self.prep):
            return "writing"
        # Someone may have written down a question of their own before anything else.
        return "ready" if any(row.topic != "own" for row in self.questions) else "none"

    @property
    def problem(self) -> str | None:
        """Why the questions aren't in a model's words."""
        if self.prep is None or _is_busy(self.prep):
            return None
        return "broke_off" if self.prep.status == "writing" else self.prep.problem

    def outline(self, question: InterviewQuestion) -> list[Point]:
        """What helps with an answer: what they've said before, and what the profile has."""
        asked = as_asked(question)
        before: list[Point] = []
        if (said := self.notes.get(_key(asked))) and not question.notes:
            before.append(Point("yours", f"What you wrote down for {said.company}", said.text))
        elif said := self.answers.get(question.question):
            before.append(Point("yours", f"What you told {said.company}", said.text))
        return [*before, *outline_of(asked, self.sides)]


def as_asked(row: InterviewQuestion) -> Asked:
    why = Line(**row.why) if row.why else None
    return Asked(row.topic, row.question, row.about, row.then_ask, why)  # type: ignore[arg-type]


def _key(asked: Asked) -> Key:
    about = asked.about or (asked.why.text if asked.topic == "work" and asked.why else "")
    return asked.topic, about


def _is_busy(prep: InterviewPrep) -> bool:
    return prep.status == "writing" and prep.updated_at > datetime.now(UTC) - QUIET


async def read(session: AsyncSession, application: Application) -> Preparation:
    """Everything there is, with the ad and the profile as they are now."""
    sides = await read_both_sides(session, application)
    now = await planned.now_for(session, application.user_id)
    ahead = planned.next_of(await planned.all_of(session, application.id), now)
    focus = focus_of(ahead)
    along = None
    if ahead and planned.is_in_person(ahead):
        along = to_take_along(await attachments.all_of(session, application.user_id))
    prep = await session.get(InterviewPrep, application.id, populate_existing=True)
    if prep is None:
        return Preparation(None, focus, sides, along=along)
    rows = await questions_of(session, application.id)
    order = {topic: float(at) for at, topic in enumerate(order_for(focus))}
    # What another employer has asked them is about how they go about things, most of the time.
    order |= {"heard": order["story"] + 0.5}
    rows.sort(key=lambda row: (order[_heard(row) or row.topic], row.position))
    tries: dict[uuid.UUID, list[InterviewTry]] = {}
    for each in await session.scalars(
        select(InterviewTry)
        .where(InterviewTry.question_id.in_([row.id for row in rows]))
        .order_by(InterviewTry.created_at, InterviewTry.id)
    ):
        tries.setdefault(each.question_id, []).append(each)
    only_theirs = [row.question for row in rows if row.topic == "practical"]
    given = await earlier_answers(session, application, only_theirs)
    return Preparation(
        prep,
        focus,
        sides,
        questions=[row for row in rows if row.topic != "for_them"],
        for_them=[row for row in rows if row.topic == "for_them"],
        tries=tries,
        notes=await _notes_elsewhere(session, application),
        answers={
            question: Said(answer.body, as_people_say(answer.company))
            for question, answer in given.items()
        },
        along=along,
    )


def _heard(row: InterviewQuestion) -> str | None:
    return "heard" if row.topic == "own" and row.why else None


async def questions_of(session: AsyncSession, application_id: uuid.UUID) -> list[InterviewQuestion]:
    rows = await session.scalars(
        select(InterviewQuestion)
        .where(InterviewQuestion.application_id == application_id)
        .order_by(InterviewQuestion.position, InterviewQuestion.created_at, InterviewQuestion.id)
        .execution_options(populate_existing=True)
    )
    return list(rows)


async def find_question(
    session: AsyncSession, user_id: uuid.UUID, question_id: uuid.UUID
) -> tuple[InterviewQuestion, Application]:
    row = (
        await session.execute(
            select(InterviewQuestion, Application)
            .join(Application, Application.id == InterviewQuestion.application_id)
            .where(InterviewQuestion.id == question_id, Application.user_id == user_id)
        )
    ).one_or_none()
    if row is None:
        raise NoSuchQuestion
    return row[0], row[1]


# From other applications


def _elsewhere(application: Application) -> Select[InterviewQuestion, str]:
    return (
        select(InterviewQuestion, Job.company_name)
        .join(Application, Application.id == InterviewQuestion.application_id)
        .join(Job, Job.id == Application.job_id)
        .where(
            Application.user_id == application.user_id,
            InterviewQuestion.application_id != application.id,
            # Why someone wants to work there is a matter of its own.
            InterviewQuestion.topic.not_in(("motive", "for_them")),
        )
        .order_by(InterviewQuestion.updated_at.desc(), InterviewQuestion.id)
        .limit(200)
    )


async def _notes_elsewhere(session: AsyncSession, application: Application) -> dict[Key, Said]:
    """The latest notes on each question, from the other applications."""
    rows = await session.execute(_elsewhere(application).where(InterviewQuestion.notes != ""))
    found: dict[Key, Said] = {}
    for row, company in rows:
        found.setdefault(_key(as_asked(row)), Said(row.notes, as_people_say(company)))
    return found


async def _asked_elsewhere(
    session: AsyncSession, application: Application
) -> list[InterviewQuestion]:
    """What other employers have really asked them, the latest first."""
    rows = await session.execute(_elsewhere(application).where(InterviewQuestion.asked))
    return [
        InterviewQuestion(
            topic="own",
            question=row.question,
            why={"text": f"{as_people_say(company)} asked you this.", "where": None},
            notes=row.notes,
        )
        for row, company in rows
        if not names_company(row.question, company) and not only_they_know(row.question)
    ]


# Getting ready


async def get_ready_soon(session: AsyncSession, application: Application) -> None:
    """Have the scheduler do it, for someone who has just added an interview."""
    await enqueue(
        session,
        PREPARE,
        {"application_id": str(application.id)},
        idempotency_key=f"{PREPARE}:{application.id}",
        priority=1,
    )


async def get_ready_behind(
    session: AsyncSession, settings: Settings, application_id: uuid.UUID
) -> str:
    """What the scheduler does. Whoever has opened the page in the meantime has it already."""
    application = await session.get(Application, application_id, with_for_update=True)
    if application is None or (await read(session, application)).status != "none":
        return "nothing to do"
    await prepare(session, settings, application, seconds=SECONDS_BEHIND)
    return "ready"


async def prepare_for(
    session: AsyncSession, settings: Settings, application: Application, *, with_model: bool = True
) -> None:
    """The same for someone who's waiting. It counts for the day when a model has a part in it.
    `application` has to be locked. Commits."""
    if with_model and not await use_one(session, application.user_id, "prepare_interview"):
        raise LimitReached("prepare_interview")
    await prepare(session, settings, application, with_model=with_model)
    prep = await session.get_one(InterviewPrep, application.id, populate_existing=True)
    if with_model and prep.made_by is None:
        await give_back(session, application.user_id, "prepare_interview")
        await session.commit()


async def prepare(
    session: AsyncSession,
    settings: Settings,
    application: Application,
    *,
    with_model: bool = True,
    seconds: float = SECONDS,
) -> None:
    """Put the questions together. When there are some already, those that the person has done
    something with stay, and the rest are chosen again. `application` has to be locked.
    Commits."""
    prep = await session.get(InterviewPrep, application.id, populate_existing=True)
    if prep and _is_busy(prep):
        raise StillPreparing
    prep, sides = await choose(session, application)
    prep.status = "writing" if with_model else "ready"
    await session.commit()
    if with_model:
        await _word(session, settings, application, sides, seconds)


async def choose(
    session: AsyncSession, application: Application
) -> tuple[InterviewPrep, BothSides]:
    """The part that needs no model. The caller commits, and has locked `application`."""
    sides = await read_both_sides(session, application)
    now = await planned.now_for(session, application.user_id)
    ahead = planned.next_of(await planned.all_of(session, application.id), now)
    await _put_questions(session, application, sides, focus_of(ahead))
    prep = await session.get(InterviewPrep, application.id, populate_existing=True)
    if prep is None:
        prep = InterviewPrep(application_id=application.id)
        session.add(prep)
    prep.status = "ready"
    prep.made_by = prep.problem = prep.retry_at = None
    prep.updated_at = datetime.now(UTC)
    await board.see_if_started(session, application)
    await session.flush()
    return prep, sides


async def _put_questions(
    session: AsyncSession, application: Application, sides: BothSides, focus: Focus | None
) -> None:
    there = await questions_of(session, application.id)
    practised = set(
        await session.scalars(
            select(InterviewTry.question_id)
            .where(InterviewTry.question_id.in_([row.id for row in there]))
            .distinct()
        )
    )
    kept = [row for row in there if is_theirs(row) or row.id in practised]
    for row in there:
        if row not in kept:
            await session.delete(row)
    chosen = sum(row.chosen for row in kept)
    keys = {_key(as_asked(row)) for row in kept if row.topic != "own"}
    said = [row.question for row in kept]

    def is_new(question: str, key: Key | None = None) -> bool:
        return key not in keys and all(alike(question, each) < ALIKE for each in said)

    new: list[InterviewQuestion] = []
    for each in [*likely_questions(sides), *questions_for_them(sides, focus)]:
        if is_new(each.question, _key(each)):
            new.append(_as_row(each))
            if each.topic == "for_them" and chosen < CHOSEN:
                new[-1].chosen, chosen = True, chosen + 1
    said += [row.question for row in new]
    elsewhere = [
        row for row in await _asked_elsewhere(session, application) if is_new(row.question)
    ]
    for position, row in enumerate([*new, *elsewhere[:MOST_FROM_ELSEWHERE]]):
        row.application_id, row.position = application.id, position
        session.add(row)
    await session.flush()


def is_theirs(row: InterviewQuestion) -> bool:
    """Whether the person has done something with it. "Ready" says so for a question of their
    own choice too: they've decided whether to ask it."""
    return row.topic == "own" or bool(row.notes) or row.ready or row.asked


def _as_row(each: Asked) -> InterviewQuestion:
    return InterviewQuestion(
        topic=each.topic,
        about=each.about,
        question=each.question,
        then_ask=each.then_ask,
        why=asdict(each.why) if each.why else None,
    )


async def _word(
    session: AsyncSession,
    settings: Settings,
    application: Application,
    sides: BothSides,
    seconds: float,
) -> None:
    """Have a model word the new ones. Without one they stay as the rules wrote them."""
    application_id, user_id = application.id, application.user_id
    rows = [row for row in await questions_of(session, application_id) if not is_theirs(row)]
    before = {row.id: as_asked(row) for row in rows}
    values: dict[str, Any] = {"status": "ready", "problem": None, "retry_at": None}
    try:
        routes = await routes_for(session, settings, user_id, "interview")
        found = await word_them(
            session, settings, list(before.values()), sides, user_id=user_id, routes=routes,
            seconds=seconds,
        )  # fmt: skip
    except NoModelAvailable as exc:
        busy: Problem = "models_busy" if exc.configured else "models_missing"
        values |= {"problem": busy, "retry_at": exc.retry_at}
    except Exception:
        log.exception("The questions for %s stay as the rules wrote them", application_id)
        await session.rollback()
        values["problem"] = "broke_off"
    else:
        values["made_by"] = found.made_by
        for (question_id, old), new in zip(before.items(), found.asked, strict=True):
            if new != old:
                # Not when the person has begun with it in the meantime.
                await session.execute(
                    update(InterviewQuestion)
                    .where(
                        InterviewQuestion.id == question_id,
                        InterviewQuestion.notes == "",
                        InterviewQuestion.ready.is_(False),
                        InterviewQuestion.asked.is_(False),
                    )
                    .values(question=new.question, then_ask=new.then_ask)
                    .execution_options(synchronize_session=False)
                )
        if found.turned_down:
            log.info("Turned down for %s: %s", application_id, "; ".join(found.turned_down))
    await session.execute(
        update(InterviewPrep)
        .where(InterviewPrep.application_id == application_id)
        .values(**values)
        .execution_options(synchronize_session=False)
    )
    await session.commit()


# Changing


async def add_question(
    session: AsyncSession,
    application: Application,
    question: str,
    *,
    for_them: bool = False,
    asked: bool = False,
) -> InterviewQuestion:
    """One of the person's own, or the one that's there already in nearly the same words. The
    caller commits. `application` has to be locked."""
    there = await questions_of(session, application.id)
    for row in there:
        if (row.topic == "for_them") == for_them and alike(question, row.question) >= SAME:
            row.asked = row.asked or asked
            row.chosen = row.chosen or for_them
            await session.flush()
            return row
    if len(there) >= MAX_QUESTIONS:
        raise TooManyQuestions
    topic: Topic = "for_them" if for_them else "own"
    row = InterviewQuestion(
        application_id=application.id,
        position=max((each.position for each in there), default=-1) + 1,
        topic=topic,
        question=question,
        chosen=for_them,
        # They've decided on it.
        ready=for_them,
        asked=asked,
    )
    session.add(row)
    if await session.get(InterviewPrep, application.id) is None:
        session.add(InterviewPrep(application_id=application.id))
    await session.flush()
    await board.see_if_started(session, application)
    return row


async def keep_try(
    session: AsyncSession,
    question_id: uuid.UUID,
    *,
    asked: str,
    answer: str,
    seconds: int | None,
    remarks: Mapping[str, Any],
    made_by: str | None,
) -> InterviewTry:
    """The caller commits."""
    row = InterviewTry(
        question_id=question_id,
        asked=asked,
        answer=answer,
        seconds=seconds,
        remarks=dict(remarks),
        made_by=made_by,
    )
    session.add(row)
    await session.flush()
    newest = (
        select(InterviewTry.id)
        .where(InterviewTry.question_id == question_id)
        .order_by(InterviewTry.created_at.desc(), InterviewTry.id)
        .limit(MAX_TRIES)
    )
    await session.execute(
        delete(InterviewTry)
        .where(InterviewTry.question_id == question_id, InterviewTry.id.not_in(newest))
        .execution_options(synchronize_session=False)
    )
    await session.refresh(row)
    return row


async def forget_try(session: AsyncSession, user_id: uuid.UUID, try_id: uuid.UUID) -> Application:
    """The caller commits."""
    row = (
        await session.execute(
            select(InterviewTry, Application)
            .join(InterviewQuestion, InterviewQuestion.id == InterviewTry.question_id)
            .join(Application, Application.id == InterviewQuestion.application_id)
            .where(InterviewTry.id == try_id, Application.user_id == user_id)
        )
    ).one_or_none()
    if row is None:
        raise NoSuchTry
    await session.delete(row[0])
    await session.flush()
    return row[1]
