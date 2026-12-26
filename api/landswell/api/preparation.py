"""Getting ready for the interviews of an application: likely questions, practice, and one page
for the day."""

import asyncio
import uuid
from typing import Annotated, Any

from fastapi import APIRouter, File, Form, Request, Response, UploadFile

from landswell.api.attachments import Storage
from landswell.api.files import day_as_pdf, streamed
from landswell.api.packs import files_of
from landswell.api.problems import LIMIT, NONE, NOT_NOW, in_plain_words
from landswell.api.schemas import (
    ERROR_RESPONSES,
    GoodToKnowOut,
    HeardOut,
    HelpOut,
    InterviewQuestionChange,
    InterviewQuestionIn,
    InterviewQuestionOut,
    KeyPointOut,
    PreparationChange,
    PreparationOut,
    RemarkOut,
    SourceLineOut,
    SpokenOut,
    TakeAlongOut,
    TryIn,
    TryOut,
)
from landswell.applications import board
from landswell.attachments.advice import called
from landswell.attachments.kinds import label
from landswell.attachments.pack import pack_for
from landswell.core.auth import CurrentUserDep, not_in_the_demo
from landswell.core.config import Settings
from landswell.core.db import SessionDep
from landswell.core.errors import ApiError
from landswell.db.models import Application, InterviewPrep, InterviewQuestion, InterviewTry
from landswell.db.usage import DAILY_LIMITS, give_back, left_today, use_one
from landswell.demo import interview as demo
from landswell.documents.extract import MIME_TYPES
from landswell.documents.naming import name_of_file
from landswell.interviews import planned, store
from landswell.interviews.coach import Feedback, coach
from landswell.interviews.day import paper_for, points_of
from landswell.interviews.practice import look_over
from landswell.interviews.rights import good_to_know
from landswell.interviews.speech import LONGEST, MAX_BYTES, NotARecording, NothingHeard, hear
from landswell.interviews.topics import TO_PRACTISE, Asked, to_keep
from landswell.letters.questions import only_they_know
from landswell.letters.review import review
from landswell.letters.store import LimitReached
from landswell.letters.text import as_people_say
from landswell.letters.write import Writer
from landswell.llm.own import routes_for
from landswell.llm.router import NoModelAvailable
from landswell.typeset.pages import in_one
from landswell.typeset.paper import DayPaper

router = APIRouter(tags=["interviews"], responses=ERROR_RESPONSES)

_NO_MODELS = "The demo asks no models. With an account, you can {}."
_A_PDF: dict[int | str, dict[str, Any]] = {
    200: {"content": {"application/pdf": {}}, "description": "One page for the day"}
}


# What people see


def _try(row: InterviewTry) -> TryOut:
    said = row.remarks or {}
    return TryOut(
        id=row.id,
        asked=row.asked,
        answer=row.answer,
        seconds=row.seconds,
        remarks=[RemarkOut(**remark) for remark in said.get("remarks", [])],
        next_question=said.get("next"),
        made_by=row.made_by,
        created_at=row.created_at,
    )


def _question(row: InterviewQuestion, found: store.Preparation) -> InterviewQuestionOut:
    return InterviewQuestionOut(
        id=row.id,
        topic=row.topic,  # type: ignore[arg-type]
        question=row.question,
        then_ask=row.then_ask,
        why=SourceLineOut(**row.why) if row.why else None,
        outline=[HelpOut.model_validate(point) for point in found.outline(row)],
        notes=row.notes,
        ready=row.ready,
        chosen=row.chosen,
        asked=row.asked,
        can_practise=_can_practise(row),
        story=to_keep(store.as_asked(row), found.sides.grounds) if _can_practise(row) else None,
        tries=[_try(each) for each in found.tries.get(row.id, ())],
    )


def _can_practise(row: InterviewQuestion) -> bool:
    return row.topic in TO_PRACTISE


async def _out(
    session: SessionDep, user: CurrentUserDep, application_id: uuid.UUID, settings: Settings
) -> PreparationOut:
    with in_plain_words():
        application = await board.find(session, user.id, application_id)
    found = await store.read(session, application)
    now = await planned.now_for(session, user.id)
    ahead = planned.next_of(await planned.all_of(session, application.id), now)
    gap = found.sides.grounds.gap
    prep = found.prep
    return PreparationOut(
        status=found.status,
        problem=found.problem,  # type: ignore[arg-type]
        retry_at=prep and prep.retry_at,
        made_by=prep and prep.made_by,
        focus=found.focus,
        questions=[_question(row, found) for row in found.questions],
        for_them=[_question(row, found) for row in found.for_them],
        points=[KeyPointOut.model_validate(point) for point in points_of(found)],
        own_points=prep is not None and prep.points is not None,
        gap=gap and gap.said,
        good_to_know=[
            GoodToKnowOut.model_validate(note)
            for note in good_to_know(found.sides.job, ahead.held_on if ahead else now.date())
        ],
        take_along=None
        if found.along is None
        else [
            TakeAlongOut(id=paper.id, label=label(called(paper)), pages=paper.pages)
            for paper in found.along
        ],
        can_hear=not user.in_demo and bool(settings.groq_api_key or settings.cloudflare_api_token),
        practice_left=await left_today(session, user.id, "practise_answer"),
        practice_a_day=DAILY_LIMITS["practise_answer"],
    )


async def _question_out(
    session: SessionDep, user: CurrentUserDep, question_id: uuid.UUID
) -> InterviewQuestionOut:
    """The question after a change."""
    _, application = await store.find_question(session, user.id, question_id)
    found = await store.read(session, application)
    row = next(row for row in (*found.questions, *found.for_them) if row.id == question_id)
    return _question(row, found)


# All of it


@router.get("/applications/{application_id}/preparation", responses=NONE)
async def read_preparation(
    application_id: uuid.UUID, user: CurrentUserDep, session: SessionDep, request: Request
) -> PreparationOut:
    return await _out(session, user, application_id, request.app.state.settings)


@router.post("/applications/{application_id}/preparation", responses={**NONE, **NOT_NOW, **LIMIT})
async def prepare(
    application_id: uuid.UUID, user: CurrentUserDep, session: SessionDep, request: Request
) -> PreparationOut:
    """Put likely questions together, or do it again. Rules choose them, and a model words them
    for this job, which takes a few seconds. What the person has done something with stays. In the
    demo no model gets asked, but one has worded those for her next interview."""
    settings = request.app.state.settings
    with in_plain_words():
        application = await board.find(session, user.id, application_id, to_change=True)
        await store.prepare_for(session, settings, application, with_model=not user.in_demo)
    if user.in_demo:
        await demo.put_words(session, application)
        await session.commit()
    return await _out(session, user, application_id, settings)


@router.patch("/applications/{application_id}/preparation", responses=NONE)
async def change_preparation(
    application_id: uuid.UUID,
    body: PreparationChange,
    user: CurrentUserDep,
    session: SessionDep,
    request: Request,
) -> PreparationOut:
    """What to get across, in their own words."""
    with in_plain_words():
        application = await board.find(session, user.id, application_id, to_change=True)
    prep = await session.get(InterviewPrep, application.id)
    if prep is None:
        prep = InterviewPrep(application_id=application.id)
        session.add(prep)
    prep.points = body.points
    await session.commit()
    return await _out(session, user, application_id, request.app.state.settings)


@router.get(
    "/applications/{application_id}/preparation/pdf",
    response_class=Response,
    responses={**NONE, **LIMIT, **_A_PDF},
)
async def page_for_the_day(
    application_id: uuid.UUID, user: CurrentUserDep, session: SessionDep
) -> Response:
    """Time, place, people, what to get across and what to ask, in the design of the CV."""
    _, _, paper = await _day(session, user, application_id)
    return await day_as_pdf(session, user.id, paper)


@router.get(
    "/applications/{application_id}/preparation/papers",
    response_class=Response,
    responses={**NONE, **NOT_NOW, **LIMIT, **_A_PDF},
)
async def all_on_paper(
    application_id: uuid.UUID, user: CurrentUserDep, session: SessionDep, storage: Storage
) -> Response:
    """One PDF to print before the interview: the page for the day, and behind it the letter, the
    CV and the documents to take along."""
    application, found, paper = await _day(session, user, application_id)
    along = {each.id for each in found.along or ()}
    everything = await pack_for(session, application)
    going = [
        part
        for part in everything.parts
        if part.ready and (part.paper.id in along if part.paper else part.chosen)
    ]
    files = await files_of(session, storage, user.id, everything, going)
    first = await day_as_pdf(session, user.id, paper)
    data = await in_one(bytes(first.body), *(data for _, data in files))
    name = name_of_file("interview papers", as_people_say(paper.company), paper.day)
    return streamed(data, f"{name}.pdf", MIME_TYPES["pdf"])


async def _day(
    session: SessionDep, user: CurrentUserDep, application_id: uuid.UUID
) -> tuple[Application, store.Preparation, DayPaper]:
    with in_plain_words():
        application = await board.find(session, user.id, application_id)
    found = await store.read(session, application)
    now = await planned.now_for(session, user.id)
    ahead = planned.next_of(await planned.all_of(session, application.id), now)
    return application, found, paper_for(found, ahead)


# One question


@router.post(
    "/applications/{application_id}/preparation/questions",
    status_code=201,
    responses={**NONE, **NOT_NOW},
)
async def add_question(
    application_id: uuid.UUID,
    body: InterviewQuestionIn,
    user: CurrentUserDep,
    session: SessionDep,
) -> InterviewQuestionOut:
    """One that the person expects, that they want to ask, or that came up in an interview."""
    with in_plain_words():
        application = await board.find(session, user.id, application_id, to_change=True)
        row = await store.add_question(
            session, application, body.question, for_them=body.for_them, asked=body.asked
        )
    await session.commit()
    return await _question_out(session, user, row.id)


@router.patch("/interviews/questions/{question_id}", responses={**NONE, **NOT_NOW})
async def change_question(
    question_id: uuid.UUID,
    body: InterviewQuestionChange,
    user: CurrentUserDep,
    session: SessionDep,
) -> InterviewQuestionOut:
    with in_plain_words():
        row, _ = await store.find_question(session, user.id, question_id)
    if body.question and body.question != row.question:
        if not _is_their_own(row):
            raise ApiError(409, "not_yours", "Only questions that you've added can be changed.")
        row.question = body.question
    if body.notes is not None:
        row.notes = body.notes
    if body.ready is not None:
        row.ready = body.ready
    if body.asked is not None:
        row.asked = body.asked
    if body.chosen is not None and row.topic == "for_them":
        # They've decided about it, so it stays when the rest is made again.
        row.chosen, row.ready = body.chosen, True
    await session.commit()
    return await _question_out(session, user, question_id)


def _is_their_own(row: InterviewQuestion) -> bool:
    return row.topic == "own" or (row.topic == "for_them" and row.why is None)


@router.delete("/interviews/questions/{question_id}", status_code=204, responses=NONE)
async def delete_question(
    question_id: uuid.UUID, user: CurrentUserDep, session: SessionDep
) -> None:
    with in_plain_words():
        row, application = await store.find_question(session, user.id, question_id)
    await session.delete(row)
    await session.flush()
    await board.see_if_started(session, application)
    await session.commit()


@router.post(
    "/interviews/questions/{question_id}/example",
    responses={**NONE, **NOT_NOW, **LIMIT},
    dependencies=[not_in_the_demo(_NO_MODELS.format("see one way to say it"))],
)
async def show_an_example(
    question_id: uuid.UUID, user: CurrentUserDep, session: SessionDep, request: Request
) -> SpokenOut:
    """One way to say it aloud, from the profile and the person's own notes. Nothing of it is
    kept until they take it over. It counts as one of the day's answers."""
    with in_plain_words():
        row, application = await store.find_question(session, user.id, question_id)
        if only_they_know(row.question):
            raise ApiError(409, "only_you", "Only you can answer this one.")
        question, notes = row.question, row.notes
        grounds = (await store.read(session, application)).sides.grounds
        if not grounds.entries and not notes:
            raise ApiError(409, "empty_profile", "Your profile has no work or projects yet.")
        if not await use_one(session, user.id, "write_answer"):
            raise LimitReached("write_answer")
        await session.commit()
        grounds = grounds.with_own_words(notes)
        settings = request.app.state.settings
        routes = await routes_for(session, settings, user.id, "interview")
        writer = Writer(session, settings, grounds, user_id=user.id, routes=routes, seconds=60)
        try:
            written = await writer.answer(question, aloud=True)
        except NoModelAvailable:
            await give_back(session, user.id, "write_answer")
            await session.commit()
            raise
    found = review(written.body, grounds.with_question(question), named=written.named)
    return SpokenOut(
        text=written.body,
        doubts=[doubt for each in found.sentences for doubt in each.doubts],
        asks=written.asks,
        made_by=written.made_by or None,
    )


# Practice


@router.post(
    "/interviews/questions/{question_id}/heard",
    responses={**NONE, **LIMIT},
    dependencies=[not_in_the_demo(_NO_MODELS.format("say your answers out loud"))],
)
async def write_down(
    question_id: uuid.UUID,
    recording: Annotated[UploadFile, File()],
    user: CurrentUserDep,
    session: SessionDep,
    request: Request,
    language: Annotated[str, Form(pattern="^[a-z]{2}$")] = "en",
) -> HeardOut:
    """What someone says in a recording of three minutes at most. The recording isn't kept."""
    data = await recording.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ApiError(422, "file_too_large", "That recording is too long. Three minutes fit.")
    with in_plain_words():
        row, application = await store.find_question(session, user.id, question_id)
        asked = store.as_asked(row)
        grounds = (await store.read(session, application)).sides.grounds
        if not await use_one(session, user.id, "hear_answer"):
            raise LimitReached("hear_answer")
        await session.commit()
        try:
            found = await hear(
                session, request.app.state.settings, data, asked, grounds,
                language=language, user_id=user.id,
            )  # fmt: skip
        except (NoModelAvailable, NotARecording, NothingHeard):
            await give_back(session, user.id, "hear_answer")
            await session.commit()
            raise
    return HeardOut(text=found.text, seconds=min(max(found.seconds, 1), LONGEST))


@router.post(
    "/interviews/questions/{question_id}/tries", status_code=201, responses={**NONE, **LIMIT}
)
async def practise(
    question_id: uuid.UUID,
    body: TryIn,
    user: CurrentUserDep,
    session: SessionDep,
    request: Request,
) -> TryOut:
    """An answer, typed or written down from a recording, and what to make of it. Rules look at
    it, and a model adds what a listener would. The demo has only the rules."""
    with in_plain_words():
        row, application = await store.find_question(session, user.id, question_id)
        if not _can_practise(row):
            raise ApiError(409, "only_you", "This one needs a figure or a date, not practice.")
        if not await use_one(session, user.id, "practise_answer"):
            raise LimitReached("practise_answer")
        await session.commit()
    found = await store.read(session, application)
    # The one after it is about the same thing.
    asked = store.as_asked(row)
    if body.asked:
        asked = Asked(asked.topic, body.asked, asked.about, why=asked.why)
    said = await _feedback(
        session, request.app.state.settings, body, asked, row, found,
        user_id=user.id, with_model=not user.in_demo,
    )  # fmt: skip
    kept = await store.keep_try(
        session,
        question_id,
        asked=asked.question,
        answer=body.answer,
        seconds=body.seconds,
        remarks=said.as_json(),
        made_by=said.made_by,
    )
    out = _try(kept)
    await session.commit()
    return out


async def _feedback(
    session: SessionDep,
    settings: Settings,
    body: TryIn,
    asked: Asked,
    row: InterviewQuestion,
    found: store.Preparation,
    *,
    user_id: uuid.UUID,
    with_model: bool,
) -> Feedback:
    outline, grounds = found.outline(row), found.sides.grounds
    then_ask = row.then_ask if asked.question == row.question else None
    remarks = await asyncio.to_thread(look_over, body.answer, asked, outline, grounds, body.seconds)
    if with_model and not only_they_know(asked.question):
        try:
            said = await coach(
                session, settings, body.answer, asked, outline, grounds, remarks, user_id=user_id,
                routes=await routes_for(session, settings, user_id, "interview"),
            )  # fmt: skip
        except NoModelAvailable:
            pass
        else:
            return said if said.next_question else _with_next(said, then_ask)
    return Feedback(remarks, then_ask)


def _with_next(said: Feedback, question: str | None) -> Feedback:
    return Feedback(said.remarks, question, said.made_by, said.turned_down)


@router.delete("/interviews/tries/{try_id}", status_code=204, responses=NONE)
async def forget_answer(try_id: uuid.UUID, user: CurrentUserDep, session: SessionDep) -> None:
    with in_plain_words():
        await store.forget_try(session, user.id, try_id)
    await session.commit()
