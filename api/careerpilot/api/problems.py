"""What can go wrong with letters, answers and CVs, in plain words."""

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

from careerpilot.api.schemas import ErrorOut
from careerpilot.applications import board
from careerpilot.core.errors import ApiError
from careerpilot.cv.store import NoSuchChange
from careerpilot.db.usage import DAILY_LIMITS, Action
from careerpilot.letters import store
from careerpilot.llm.router import NoModelAvailable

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
    NoModelAvailable: (
        503,
        "models_busy",
        "The free models are busy right now. Try again in a few minutes.",
    ),
}
_LIMITS: dict[Action, str] = {
    "write_letter": "You've had today's {limit} letters. Try again tomorrow, or write it yourself.",
    "write_answer": "You've had today's {limit} answers. Try again tomorrow, or write it yourself.",
    "write_sentence": "You've had {limit} sentences written again today. Edit this one yourself.",
    "suggest_cv": "You've had suggestions for {limit} CVs today. Try again tomorrow.",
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
