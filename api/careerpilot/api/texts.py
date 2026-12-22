"""Letters: writing them, looking at every sentence, and approving them."""

import uuid
from collections.abc import AsyncIterator, Iterator, Sequence
from contextlib import contextmanager
from typing import Annotated, Any
from urllib.parse import quote

from fastapi import APIRouter, Depends, Request, Response
from fastapi.sse import EventSourceResponse

from careerpilot.api.schemas import (
    ERROR_RESPONSES,
    BodyIn,
    CheckedSentenceOut,
    DecisionIn,
    ErrorOut,
    LetterIn,
    SayAgainIn,
    SourceLineOut,
    TextLineOut,
    TextOut,
    TextsOut,
    WritingStepOut,
)
from careerpilot.applications import board
from careerpilot.core.auth import CurrentUserDep
from careerpilot.core.db import SessionDep
from careerpilot.core.errors import ApiError
from careerpilot.core.live import Live
from careerpilot.db.models import Application, ApplicationText, Job, Profile
from careerpilot.db.usage import DAILY_LIMITS, Action, left_today
from careerpilot.documents.extract import MIME_TYPES
from careerpilot.letters import store
from careerpilot.letters.claims import Grounds
from careerpilot.letters.review import Sentence, advice_on
from careerpilot.llm.grounding import Line
from careerpilot.llm.router import NoModelAvailable

router = APIRouter(tags=["letters"], responses=ERROR_RESPONSES)

WORD = MIME_TYPES["docx"]

_PROBLEMS: dict[type[Exception], tuple[int, str, str]] = {
    board.NoSuchApplication: (404, "not_found", "We couldn't find that application."),
    store.NoSuchText: (404, "not_found", "We couldn't find that text."),
    store.NoSuchSentence: (
        409,
        "changed",
        "The text has changed since this page showed it. Have another look.",
    ),
    store.StillWriting: (409, "still_writing", "It's still being written. Give it a moment."),
    store.EmptyProfile: (
        409,
        "empty_profile",
        "Your profile has no work or projects to write about yet. Add some first.",
    ),
    store.InDoubt: (
        409,
        "in_doubt",
        "Some sentences say more than your profile. Settle those first.",
    ),
    store.NothingBefore: (409, "nothing_before", "There's no version before this one."),
    store.NothingBetter: (
        409,
        "nothing_better",
        "Nothing better came of it. Say what you'd like to change, or edit it yourself.",
    ),
    NoModelAvailable: (
        503,
        "models_busy",
        "The free models are busy right now. Try again in a few minutes.",
    ),
}
_LIMITS: dict[Action, str] = {
    "write_letter": "You've had today's {limit} letters. Try again tomorrow, or write it yourself.",
    "write_sentence": "You've had {limit} sentences written again today. Edit this one yourself.",
}
_NONE: dict[int | str, dict[str, Any]] = {404: {"model": ErrorOut, "description": "No such text"}}
_NOT_NOW: dict[int | str, dict[str, Any]] = {
    409: {"model": ErrorOut, "description": "Not in the state it's in"}
}
_LIMIT: dict[int | str, dict[str, Any]] = {
    429: {"model": ErrorOut, "description": "Today's are used up"}
}


@contextmanager
def _in_plain_words() -> Iterator[None]:
    try:
        yield
    except store.LimitReached as exc:
        said = _LIMITS[exc.action].format(limit=DAILY_LIMITS[exc.action])
        raise ApiError(429, "daily_limit", said) from exc
    except tuple(_PROBLEMS) as exc:
        raise ApiError(*_PROBLEMS[type(exc)]) from exc


# What people see


def _lines(lines: Sequence[Line]) -> list[SourceLineOut]:
    return [SourceLineOut(text=line.text, where=line.where) for line in lines]


def _sentence(sentence: Sentence) -> CheckedSentenceOut:
    return CheckedSentenceOut(
        text=sentence.text,
        doubts=list(sentence.doubts),
        vouched=sentence.vouched,
        habits=[str(habit) for habit in sentence.habits],
        kept=sentence.kept,
        ad=_lines(sentence.rests_on.ad),
        profile=_lines(sentence.rests_on.profile),
    )


def _out(text: ApplicationText, grounds: Grounds) -> TextOut:
    found = store.look_over(text, grounds)
    return TextOut(
        id=text.id,
        kind=text.kind,  # type: ignore[arg-type]
        question=text.question,
        max_chars=text.max_chars,
        own_words=text.own_words,
        short=text.short,
        status=text.status,  # type: ignore[arg-type]
        body=text.body,
        lines=[
            TextLineOut(
                kind=line.kind, gap=line.gap, sentences=[_sentence(each) for each in line.sentences]
            )
            for line in found.lines
        ],
        words=found.words,
        in_doubt=found.in_doubt,
        could_be_plainer=found.could_be_plainer,
        advice=advice_on(found, letter=text.kind == "letter"),
        steps=[WritingStepOut(**step) for step in text.steps],
        made_by=text.made_by,
        problem=text.problem,  # type: ignore[arg-type]
        retry_at=text.retry_at,
        has_previous=text.previous is not None,
        approved_at=text.approved_at,
        updated_at=text.updated_at,
    )


async def _now(session: SessionDep, text: ApplicationText, application: Application) -> TextOut:
    """The text after a change."""
    await session.commit()
    await session.refresh(text)
    return _out(text, await store.read_grounds(session, application))


# One application's texts


@router.get("/applications/{application_id}/texts", responses=_NONE)
async def read_texts(
    application_id: uuid.UUID, user: CurrentUserDep, session: SessionDep
) -> TextsOut:
    with _in_plain_words():
        application = await board.find(session, user.id, application_id)
    texts = await store.texts_of(session, application)
    grounds = await store.read_grounds(session, application)
    return TextsOut(
        letter=next((_out(text, grounds) for text in texts if text.kind == "letter"), None),
        can_write=bool(grounds.entries),
        letters_left=await left_today(session, user.id, "write_letter"),
        letters_a_day=DAILY_LIMITS["write_letter"],
    )


async def _begun(
    application_id: uuid.UUID,
    body: LetterIn,
    user: CurrentUserDep,
    session: SessionDep,
    request: Request,
) -> AsyncIterator[Live]:
    with _in_plain_words():
        application = await board.find(session, user.id, application_id, to_change=True)
        text_id = await store.begin_letter(
            session, application, own_words=body.own_words, short=body.short
        )
    state = request.app.state
    async with store.write(state.sessionmaker, state.settings, text_id) as live:
        yield live


@router.post(
    "/applications/{application_id}/letter",
    response_class=EventSourceResponse,
    responses={**_NONE, **_NOT_NOW, **_LIMIT},
)
async def write_letter(
    live: Annotated[Live, Depends(_begun)], request: Request
) -> AsyncIterator[TextOut]:
    """Have a cover letter written. The answer is a stream: the whole letter again after every
    step. A letter that was there before stays until the new one is done.

    Closing the stream doesn't stop it. GET the texts to see how it went.
    """
    async for _ in live.changes():
        async with request.app.state.sessionmaker() as session:
            if text := await session.get(ApplicationText, live.id):
                application = await session.get_one(Application, text.application_id)
                yield _out(text, await store.read_grounds(session, application))


@router.put("/applications/{application_id}/letter", responses={**_NONE, **_NOT_NOW})
async def save_own_letter(
    application_id: uuid.UUID, body: BodyIn, user: CurrentUserDep, session: SessionDep
) -> TextOut:
    """Bring a letter of your own, and see what the checks make of it."""
    with _in_plain_words():
        application = await board.find(session, user.id, application_id, to_change=True)
        letter = await store.save_own(session, application, body.body)
    return await _now(session, letter, application)


# One text


@router.put("/texts/{text_id}", responses={**_NONE, **_NOT_NOW})
async def edit_text(
    text_id: uuid.UUID, body: BodyIn, user: CurrentUserDep, session: SessionDep
) -> TextOut:
    with _in_plain_words():
        text, application = await store.find(session, user.id, text_id, to_change=True)
    store.change(text, body.body)
    return await _now(session, text, application)


@router.delete("/texts/{text_id}", status_code=204, responses={**_NONE, **_NOT_NOW})
async def delete_text(text_id: uuid.UUID, user: CurrentUserDep, session: SessionDep) -> None:
    with _in_plain_words():
        text, application = await store.find(session, user.id, text_id, to_change=True)
    await store.delete(session, application, text)
    await session.commit()


@router.post("/texts/{text_id}/sentences", responses={**_NONE, **_NOT_NOW})
async def decide_on_sentence(
    text_id: uuid.UUID, body: DecisionIn, user: CurrentUserDep, session: SessionDep
) -> TextOut:
    with _in_plain_words():
        text, application = await store.find(session, user.id, text_id, to_change=True)
        store.decide(text, body.sentence, body.decision)
    return await _now(session, text, application)


@router.post(
    "/texts/{text_id}/sentences/again",
    responses={
        **_NONE,
        **_NOT_NOW,
        **_LIMIT,
        503: {"model": ErrorOut, "description": "Every model is busy"},
    },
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
    with _in_plain_words():
        await store.say_again(session, settings, user.id, text_id, body.sentence, body.wish)
        text, application = await store.find(session, user.id, text_id)
    return await _now(session, text, application)


@router.post("/texts/{text_id}/approve", responses={**_NONE, **_NOT_NOW})
async def approve_text(text_id: uuid.UUID, user: CurrentUserDep, session: SessionDep) -> TextOut:
    """Say that it's true and ready to send. Every sentence in doubt has to be settled first."""
    with _in_plain_words():
        text, application = await store.find(session, user.id, text_id, to_change=True)
        grounds = await store.read_grounds(session, application)
        await store.approve(session, application, text, grounds)
    return await _now(session, text, application)


@router.get(
    "/texts/{text_id}/word",
    response_class=Response,
    responses={**_NONE, **_NOT_NOW, 200: {"content": {WORD: {}}, "description": "A Word file"}},
)
async def as_word(text_id: uuid.UUID, user: CurrentUserDep, session: SessionDep) -> Response:
    """An approved letter as a Word file."""
    # It takes a moment to load, and few requests need it.
    from careerpilot.letters.word import letter_as_word, sender_of

    with _in_plain_words():
        text, application = await store.find(session, user.id, text_id)
    if text.status != "approved":
        raise ApiError(409, "not_approved", "Approve it first, and then you can download it.")
    job = await session.get_one(Job, application.job_id)
    sender = sender_of(await session.get_one(Profile, user.id))
    today = await board.today_for(session, user.id)
    file = letter_as_word(text.body, sender, job=job.title, company=job.company_name, on=today)
    name = f"Cover letter, {job.company_name}.docx"
    return Response(
        file,
        media_type=WORD,
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(name)}"},
    )


@router.post("/texts/{text_id}/previous", responses={**_NONE, **_NOT_NOW})
async def go_back(text_id: uuid.UUID, user: CurrentUserDep, session: SessionDep) -> TextOut:
    """Go back to the version before this one. Doing it twice changes nothing."""
    with _in_plain_words():
        text, application = await store.find(session, user.id, text_id, to_change=True)
        store.go_back(text)
    return await _now(session, text, application)
