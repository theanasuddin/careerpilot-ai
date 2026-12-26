"""What can go wrong with letters, answers, CVs, interviews, samples of someone's writing and the
models they pick, in plain words."""

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

from landswell.api.schemas import ErrorOut
from landswell.applications import board
from landswell.core.errors import ApiError
from landswell.cv.store import NoSuchChange
from landswell.db.usage import DAILY_LIMITS, Action
from landswell.interviews import speech
from landswell.interviews import store as preparing
from landswell.letters import store
from landswell.llm import openrouter, own
from landswell.llm.router import NoModelAvailable
from landswell.voice import store as writing
from landswell.voice.writing import MOST_SAMPLES

_PROBLEMS: dict[type[Exception], tuple[int, str, str]] = {
    board.NoSuchApplication: (404, "not_found", "We couldn't find that application."),
    store.NoSuchText: (404, "not_found", "We couldn't find that text."),
    store.NoSuchSentence: (
        409,
        "changed",
        "The text has changed since this page showed it. Have another look.",
    ),
    NoSuchChange: (
        409,
        "changed",
        "Your CV has changed since this page showed it. Have another look.",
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
    store.TooManyQuestions: (
        409,
        "too_many_questions",
        f"There's room for {store.MAX_QUESTIONS} questions. Delete one you don't need.",
    ),
    store.NothingBefore: (409, "nothing_before", "There's no version before this one."),
    store.NothingBetter: (
        409,
        "nothing_better",
        "Nothing better came of it. Say what you'd like to change, or edit it yourself.",
    ),
    preparing.NoSuchQuestion: (404, "not_found", "We couldn't find that question."),
    preparing.NoSuchTry: (404, "not_found", "We couldn't find that answer."),
    preparing.StillPreparing: (
        409,
        "still_writing",
        "Your questions are being put together. Give it a moment.",
    ),
    preparing.TooManyQuestions: (
        409,
        "too_many_questions",
        f"There's room for {preparing.MAX_QUESTIONS} questions. Delete one you don't need.",
    ),
    speech.NotARecording: (
        422,
        "not_a_recording",
        "We couldn't read that recording. Try again, or type your answer.",
    ),
    speech.NothingHeard: (
        422,
        "nothing_heard",
        "We couldn't hear anyone. Is the right microphone on?",
    ),
    writing.NoSuchSample: (404, "not_found", "We couldn't find that text."),
    writing.TooManySamples: (
        409,
        "too_many_texts",
        f"There's room for {MOST_SAMPLES} texts. More don't tell us anything new, so delete one "
        "first.",
    ),
    writing.NotInEnglish: (
        422,
        "not_in_english",
        "This isn't in English. Letters are written in English, so only texts in English can "
        "tell how you write.",
    ),
    writing.TooLittleText: (
        422,
        "too_little_text",
        "There are hardly any whole sentences in this. A letter, a long email or a page of a "
        "blog works well.",
    ),
    NoModelAvailable: (
        503,
        "models_busy",
        "The free models are busy right now. Try again in a few minutes.",
    ),
    own.NoSuchModel: (404, "not_found", "That model isn't on the list any more. Pick another."),
    own.NotConnected: (
        409,
        "not_connected",
        "That one takes an account of your own. Connect it first.",
    ),
    openrouter.NotAccepted: (
        409,
        "not_accepted",
        "OpenRouter didn't accept this. Connect your account again.",
    ),
    openrouter.OutOfReach: (
        503,
        "openrouter_down",
        "OpenRouter isn't answering right now. Try again in a few minutes.",
    ),
}
_LIMITS: dict[Action, str] = {
    "write_letter": "You've had today's {limit} letters. Try again tomorrow, or write it yourself.",
    "watch_letter": "You've watched {limit} letters being written today. Come back tomorrow.",
    "write_answer": "You've had today's {limit} answers. Try again tomorrow, or write it yourself.",
    "write_sentence": "You've had {limit} sentences written again today. Edit this one yourself.",
    "suggest_cv": "You've had suggestions for {limit} CVs today. Try again tomorrow.",
    "prepare_interview": "You've had questions for {limit} interviews today. Try again tomorrow.",
    "practise_answer": "You've practised {limit} answers today. That's plenty, get some sleep.",
    "hear_answer": "That was recording number {limit} today. You can still type your answers.",
}

type Responses = dict[int | str, dict[str, Any]]

NONE: Responses = {404: {"model": ErrorOut, "description": "There's no such thing"}}
NOT_NOW: Responses = {409: {"model": ErrorOut, "description": "Not in the state it's in"}}
LIMIT: Responses = {429: {"model": ErrorOut, "description": "Today's are used up"}}


@contextmanager
def in_plain_words() -> Iterator[None]:
    try:
        yield
    except store.LimitReached as exc:
        said = _LIMITS[exc.action].format(limit=DAILY_LIMITS[exc.action])
        raise ApiError(429, "daily_limit", said) from exc
    except tuple(_PROBLEMS) as exc:
        raise ApiError(*_PROBLEMS[type(exc)]) from exc
