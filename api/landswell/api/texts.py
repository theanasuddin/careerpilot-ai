"""Letters and answers: writing them, looking at every sentence, and approving them."""

import uuid
from collections.abc import AsyncIterator, Sequence
from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response
from fastapi.sse import EventSourceResponse

from landswell.api.files import A_FILE, FileFormat, file_of
from landswell.api.problems import LIMIT, NONE, NOT_NOW, in_plain_words
from landswell.api.schemas import (
    ERROR_RESPONSES,
    AnswerIn,
    BodyIn,
    CheckedSentenceOut,
    DecisionIn,
    EarlierAnswerOut,
    ErrorOut,
    LetterIn,
    MixIn,
    QuestionIn,
    RecordedLetterOut,
    SayAgainIn,
    SentenceTypoIn,
    SourceLineOut,
    SuitsOut,
    TakeOut,
    TextLineOut,
    TextOut,
    TextsOut,
    TypoOut,
    VersionOut,
    WritingStepOut,
)
from landswell.applications import board
from landswell.core.auth import CurrentUserDep, not_in_the_demo
from landswell.core.db import SessionDep
from landswell.core.errors import ApiError
from landswell.core.live import Live
from landswell.cv.wording import language_of
from landswell.db.models import Application, ApplicationText
from landswell.db.usage import DAILY_LIMITS, left_today
from landswell.demo import letter as recording
from landswell.letters import store
from landswell.letters.questions import (
    WHY_ONLY_YOU,
    only_they_know,
    story_asked_for,
    to_tell_first,
)
from landswell.letters.review import Sentence, advice_on
from landswell.letters.sources import BothSides, read_both_sides
from landswell.llm.grounding import Line
from landswell.profile.shapes import StoryTopic
from landswell.typeset.store import letter_for

router = APIRouter(tags=["letters"], responses=ERROR_RESPONSES)

# What people see


def _lines(lines: Sequence[Line]) -> list[SourceLineOut]:
    return [SourceLineOut(text=line.text, where=line.where) for line in lines]


def _sentence(sentence: Sentence) -> CheckedSentenceOut:
    return CheckedSentenceOut(
        text=sentence.text,
        doubts=list(sentence.doubts),
        vouched=sentence.vouched,
        skills=list(sentence.skills),
        habits=[str(habit) for habit in sentence.habits],
        typos=[TypoOut.model_validate(typo) for typo in sentence.typos],
        kept=sentence.kept,
        ad=_lines(sentence.rests_on.ad),
        profile=_lines(sentence.rests_on.profile),
    )


def _to_tell_first(text: ApplicationText, sides: BothSides) -> str | None:
    """What a question waits for, before anyone has tried to answer it."""
    if text.body or text.own_words or not text.question or only_they_know(text.question):
        return None
    return to_tell_first(text.question, _told(sides))


def _new_story(text: ApplicationText, sides: BothSides) -> StoryTopic | None:
    """What they're asked to tell about here and haven't told about on their profile."""
    if not text.question or only_they_know(text.question):
        return None
    topic = story_asked_for(text.question)
    return None if topic in _told(sides) else topic


def _told(sides: BothSides) -> list[StoryTopic]:
    return [story.topic for story in sides.grounds.stories if story.for_models]


def _version_before(text: ApplicationText) -> VersionOut | None:
    if not text.previous:
        return None
    before = store.before(text)
    return VersionOut(
        tone=before.tone,  # type: ignore[arg-type]
        opens=before.opens,  # type: ignore[arg-type]
        made_by=before.made_by,
        was_approved=before.approved_at is not None,
    )


def _out(
    text: ApplicationText, sides: BothSides, earlier: store.EarlierAnswer | None = None
) -> TextOut:
    found = store.look_over(text, sides)
    topic = only_they_know(text.question) if text.question else None
    return TextOut(
        id=text.id,
        kind=text.kind,  # type: ignore[arg-type]
        question=text.question,
        max_chars=text.max_chars,
        only_you=WHY_ONLY_YOU[topic] if topic else None,
        asks=text.asks or _to_tell_first(text, sides),
        story=_new_story(text, sides),
        earlier=EarlierAnswerOut.model_validate(earlier) if earlier else None,
        own_words=text.own_words,
        short=text.short,
        tone=text.tone,  # type: ignore[arg-type]
        opens=text.opens,  # type: ignore[arg-type]
        status=text.status,  # type: ignore[arg-type]
        body=text.body,
        language=language_of(text.body),
        lines=[
            TextLineOut(
                kind=line.kind, gap=line.gap, sentences=[_sentence(each) for each in line.sentences]
            )
            for line in found.lines
        ],
        words=found.words,
        chars=len(text.body),
        checked=found.checked,
        in_doubt=found.in_doubt,
        could_be_plainer=found.could_be_plainer,
        misspelt=found.misspelt,
        advice=advice_on(found, letter=text.kind == "letter"),
        steps=[WritingStepOut(**step) for step in text.steps],
        made_by=text.made_by,
        problem=text.problem,  # type: ignore[arg-type]
        retry_at=text.retry_at,
        before=_version_before(text),
        approved_at=text.approved_at,
        updated_at=text.updated_at,
    )


async def _now(session: SessionDep, text: ApplicationText, application: Application) -> TextOut:
    """The text after a change."""
    await session.commit()
    await session.refresh(text)
    sides = await read_both_sides(session, application)
    return _out(text, sides, await _earlier(session, text, application))


async def _earlier(
    session: SessionDep, text: ApplicationText, application: Application
) -> store.EarlierAnswer | None:
    if text.body or not text.question:
        return None
    found = await store.earlier_answers(session, application, [text.question])
    return found.get(text.question)


# One application's texts


@router.get("/applications/{application_id}/texts", responses=NONE)
async def read_texts(
    application_id: uuid.UUID, user: CurrentUserDep, session: SessionDep, request: Request
) -> TextsOut:
    with in_plain_words():
        application = await board.find(session, user.id, application_id)
    texts = await store.texts_of(session, application)
    letter = next((text for text in texts if text.kind == "letter"), None)
    sides = await read_both_sides(session, application)
    open_ones = [text.question for text in texts if text.question and not text.body]
    earlier = await store.earlier_answers(session, application, open_ones)
    settings = request.app.state.settings
    return TextsOut(
        letter=_out(letter, sides) if letter else None,
        better_writer=letter is not None
        and not user.in_demo
        and await store.better_writer(session, settings, letter, sides),
        answers=[
            _out(text, sides, None if text.body else earlier.get(text.question))
            for text in texts
            if text.question
        ],
        can_write=bool(sides.grounds.entries),
        suits=SuitsOut.model_validate(sides.suits),
        usual_tone=sides.voice().name,
        has_own_tone=sides.writing.manner is not None,
        letters_left=await left_today(session, user.id, "write_letter"),
        letters_a_day=DAILY_LIMITS["write_letter"],
        answers_left=await left_today(session, user.id, "write_answer"),
        answers_a_day=DAILY_LIMITS["write_answer"],
        recorded=await _recorded(session, user),
    )


_ONLY_RECORDED = (
    "The demo asks no models. It can show you how one wrote the letter to "
    f"{recording.FOR}, and you can paste one of your own to have it checked."
)


async def _recorded(session: SessionDep, user: CurrentUserDep) -> RecordedLetterOut | None:
    shown = await recording.on_show(session, user.id) if user.in_demo else None
    return shown and RecordedLetterOut(
        application_id=shown.application.id,
        company=recording.FOR,
        takes=[TakeOut.model_validate(take) for take in shown.takes],
    )


async def _states(live: Live, request: Request) -> AsyncIterator[TextOut]:
    """The whole text again after every step."""
    async for _ in live.changes():
        async with request.app.state.sessionmaker() as session:
            if text := await session.get(ApplicationText, live.id):
                application = await session.get_one(Application, text.application_id)
                yield _out(text, await read_both_sides(session, application))


async def _begun(
    application_id: uuid.UUID,
    body: LetterIn,
    user: CurrentUserDep,
    session: SessionDep,
    request: Request,
) -> AsyncIterator[Live]:
    state = request.app.state
    first, second = body.opens, store.other_opening(body.own_words) if body.two else None
    with in_plain_words():
        application = await board.find(session, user.id, application_id, to_change=True)
        if user.in_demo:
            shown = await recording.on_show(session, user.id)
            if shown is None or shown.application.id != application.id:
                raise ApiError(403, "demo", _ONLY_RECORDED)
            take = shown.closest(body.tone, first)
            text_id = await store.begin_letter(
                session, application, tone=take.tone, opens=take.opens, counts_as="watch_letter"
            )
            writing = store.written_by(
                recording.play, state.sessionmaker, text_id,
                then=shown.other_than(take) if second else None, counts_as="watch_letter",
            )  # fmt: skip
        else:
            text_id = await store.begin_letter(
                session,
                application,
                own_words=body.own_words,
                short=body.short,
                tone=body.tone,
                opens=first,
            )
            writing = store.write(state.sessionmaker, state.settings, text_id, then=second)
    async with writing as live:
        yield live


@router.post(
    "/applications/{application_id}/letter",
    response_class=EventSourceResponse,
    responses={**NONE, **NOT_NOW, **LIMIT},
)
async def write_letter(
    live: Annotated[Live, Depends(_begun)], request: Request
) -> AsyncIterator[TextOut]:
    """Have a cover letter written. The answer is a stream: the whole letter again after every
    step. A letter that was there before stays until the new one is done.

    Closing the stream doesn't stop it. GET the texts to see how it went. In the demo it's a
    recording, for the application that the texts name under `recorded`.
    """
    async for state in _states(live, request):
        yield state


@router.put("/applications/{application_id}/letter", responses={**NONE, **NOT_NOW})
async def save_own_letter(
    application_id: uuid.UUID, body: BodyIn, user: CurrentUserDep, session: SessionDep
) -> TextOut:
    """Bring a letter of your own, and see what the checks make of it."""
    with in_plain_words():
        application = await board.find(session, user.id, application_id, to_change=True)
        letter = await store.save_own(session, application, body.body)
    return await _now(session, letter, application)


@router.post("/applications/{application_id}/answers", responses={**NONE, **NOT_NOW})
async def add_question(
    application_id: uuid.UUID, body: QuestionIn, user: CurrentUserDep, session: SessionDep
) -> TextOut:
    """A question from the form. POST its draft next, or PUT an answer of your own."""
    with in_plain_words():
        application = await board.find(session, user.id, application_id, to_change=True)
        text = await store.add_question(session, application, body.question, body.max_chars)
    return await _now(session, text, application)


async def _answer_begun(
    text_id: uuid.UUID,
    body: AnswerIn,
    user: CurrentUserDep,
    session: SessionDep,
    request: Request,
) -> AsyncIterator[Live]:
    with in_plain_words():
        text, application = await store.find(session, user.id, text_id, to_change=True)
        if not text.question:
            raise store.NoSuchText
        await store.begin_answer(session, application, text, body.own_words, body.tone)
    state = request.app.state
    async with store.write(state.sessionmaker, state.settings, text_id) as live:
        yield live


@router.post(
    "/texts/{text_id}/draft",
    response_class=EventSourceResponse,
    responses={**NONE, **NOT_NOW, **LIMIT},
    dependencies=[
        not_in_the_demo(
            "The demo asks no models, so it can't answer this. Type an answer yourself, and "
            "you'll see what the checks make of it."
        )
    ],
)
async def write_answer(
    live: Annotated[Live, Depends(_answer_begun)], request: Request
) -> AsyncIterator[TextOut]:
    """Have a question answered. A stream like the one for a letter. It can end in `asks`, a
    question to the person, when the profile doesn't have what the answer needs."""
    async for state in _states(live, request):
        yield state


# One text


@router.put("/texts/{text_id}", responses={**NONE, **NOT_NOW})
async def edit_text(
    text_id: uuid.UUID, body: BodyIn, user: CurrentUserDep, session: SessionDep
) -> TextOut:
    """Change a letter or an answer. What only the person can know is approved with that."""
    with in_plain_words():
        text, application = await store.find(session, user.id, text_id, to_change=True)
    await store.save_edit(session, application, text, body.body)
    return await _now(session, text, application)


@router.delete("/texts/{text_id}", status_code=204, responses={**NONE, **NOT_NOW})
async def delete_text(text_id: uuid.UUID, user: CurrentUserDep, session: SessionDep) -> None:
    with in_plain_words():
        text, application = await store.find(session, user.id, text_id, to_change=True)
    await store.delete(session, application, text)
    await session.commit()


@router.post("/texts/{text_id}/sentences", responses={**NONE, **NOT_NOW})
async def decide_on_sentence(
    text_id: uuid.UUID, body: DecisionIn, user: CurrentUserDep, session: SessionDep
) -> TextOut:
    with in_plain_words():
        text, application = await store.find(session, user.id, text_id, to_change=True)
        store.decide(text, body.sentence, body.decision)
    return await _now(session, text, application)


@router.post("/texts/{text_id}/sentences/correct", responses={**NONE, **NOT_NOW})
async def correct_sentence(
    text_id: uuid.UUID, body: SentenceTypoIn, user: CurrentUserDep, session: SessionDep
) -> TextOut:
    """Put a typo in a sentence right."""
    with in_plain_words():
        text, application = await store.find(session, user.id, text_id, to_change=True)
        await store.correct(
            session, application, text, body.sentence, word=body.word, meant=body.meant
        )
    return await _now(session, text, application)


@router.post(
    "/texts/{text_id}/sentences/again",
    responses={
        **NONE,
        **NOT_NOW,
        **LIMIT,
        503: {"model": ErrorOut, "description": "Every model is busy"},
    },
    dependencies=[
        not_in_the_demo(
            "The demo asks no models. You can change the sentence yourself, stand behind it or "
            "take it out."
        )
    ],
)
async def say_again(
    text_id: uuid.UUID,
    body: SayAgainIn,
    user: CurrentUserDep,
    session: SessionDep,
    request: Request,
) -> TextOut:
    """Have one sentence written again."""
    settings = request.app.state.settings
    with in_plain_words():
        await store.say_again(session, settings, user.id, text_id, body.sentence, body.wish)
        text, application = await store.find(session, user.id, text_id)
    return await _now(session, text, application)


@router.post("/texts/{text_id}/approve", responses={**NONE, **NOT_NOW})
async def approve_text(text_id: uuid.UUID, user: CurrentUserDep, session: SessionDep) -> TextOut:
    """Say that it's true and ready to send. Every sentence in doubt has to be settled first."""
    with in_plain_words():
        text, application = await store.find(session, user.id, text_id, to_change=True)
        sides = await read_both_sides(session, application)
        await store.approve(session, application, text, sides)
    return await _now(session, text, application)


async def _approved(
    text_id: uuid.UUID, user: CurrentUserDep, session: SessionDep
) -> tuple[ApplicationText, Application]:
    """A letter that may leave the app."""
    with in_plain_words():
        text, application = await store.find(session, user.id, text_id)
        if text.kind != "letter":
            raise store.NoSuchText
    if text.status != "approved":
        raise ApiError(409, "not_approved", "Approve it first, and then you can download it.")
    return text, application


type Approved = Annotated[tuple[ApplicationText, Application], Depends(_approved)]
_FILE = {**NONE, **NOT_NOW, **LIMIT, **A_FILE}


# This one comes before the one with a format, or it'd be taken for one.
@router.get("/texts/{text_id}/previous", responses={**NONE, **NOT_NOW})
async def read_previous(text_id: uuid.UUID, user: CurrentUserDep, session: SessionDep) -> TextOut:
    """The version before this one, with what the checks say about it."""
    with in_plain_words():
        text, application = await store.find(session, user.id, text_id)
        before = store.before(text)
    return _out(before, await read_both_sides(session, application))


@router.get("/texts/{text_id}/{format}", response_class=Response, responses=_FILE)
async def letter_as_file(format: FileFormat, found: Approved, session: SessionDep) -> Response:
    """An approved letter."""
    text, application = found
    letter = await letter_for(session, application, text)
    return await file_of(session, application.user_id, letter, format)


@router.post("/texts/{text_id}/previous", responses={**NONE, **NOT_NOW})
async def go_back(text_id: uuid.UUID, user: CurrentUserDep, session: SessionDep) -> TextOut:
    """Go back to the version before this one. Doing it twice changes nothing."""
    with in_plain_words():
        text, application = await store.find(session, user.id, text_id, to_change=True)
        store.go_back(text)
    return await _now(session, text, application)


@router.post("/texts/{text_id}/mix", responses={**NONE, **NOT_NOW})
async def mix_versions(
    text_id: uuid.UUID, body: MixIn, user: CurrentUserDep, session: SessionDep
) -> TextOut:
    """One letter from the best paragraphs of two versions."""
    with in_plain_words():
        text, application = await store.find(session, user.id, text_id, to_change=True)
        store.mix(text, body.paragraphs)
    return await _now(session, text, application)
