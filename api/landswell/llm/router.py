"""Picks a model for a question, and the next one when it can't answer.

Free plans run out during a day, so each kind of question has a short list of models in
order of preference. A model that said "too many requests" is left alone until the time it
named, which the `model_calls` table remembers for every running copy of the API. What someone
picked themselves (`landswell.llm.own`) goes to the front of the list.
"""

import asyncio
import logging
import math
import time
import uuid
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from typing import Any, Literal, NotRequired, TypedDict, Unpack

import httpx
from pydantic import BaseModel
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from landswell.core.config import Settings
from landswell.db.models import ModelCall
from landswell.llm.providers import (
    BGE_M3,
    CLOUDFLARE_GEMMA,
    CLOUDFLARE_GPT_OSS_120B,
    CLOUDFLARE_QWEN,
    CLOUDFLARE_WHISPER,
    EMBEDDINGGEMMA,
    GROQ_GPT_OSS_20B,
    GROQ_GPT_OSS_120B,
    GROQ_QWEN,
    GROQ_WHISPER,
    GROQ_WHISPER_TURBO,
    PICTURE_TOKENS,
    TIMEOUT,
    Embedder,
    Embeddings,
    Heard,
    Model,
    ModelError,
    Picture,
    Recording,
    Reply,
    can_ask,
    complete,
    embed,
    is_configured,
    transcribe,
)
from landswell.llm.schema import read_answer, read_text, strict_schema
from landswell.llm.trouble import in_words, trouble_with

log = logging.getLogger(__name__)

Purpose = Literal[
    "read_cv",
    "english_ad",
    "explain_match",
    "run_agent",
    "check_goal",
    "read_attachment",
    "pick_jobs",
    "write_text",
    "fix_letter",
    "suggest_cv",
    "fix_cv",
    "read_picture",
    "word_questions",
    "coach_answer",
]
EmbeddingPurpose = Literal["embed_ads", "embed_profile"]
HearingPurpose = Literal["hear_answer"]
# Whom to ask, in this order.
type Routes = Mapping[Purpose, tuple[Model, ...]]


def thinking(model: Model, effort: str, needs: int = 0) -> Model:
    """The same model with another effort than usual."""
    return replace(model, options={**model.options, "reasoning_effort": effort}, needs=needs)


ROUTES: Routes = {
    # Cloudflare takes the long CVs that don't fit Groq's minute.
    "read_cv": (GROQ_GPT_OSS_120B, CLOUDFLARE_GPT_OSS_120B),
    # Ads are public and there are more of them, so they leave Groq's best model alone.
    "english_ad": (CLOUDFLARE_GEMMA, GROQ_GPT_OSS_20B),
    # Someone is waiting for these, and Groq answers in a few seconds.
    "explain_match": (GROQ_GPT_OSS_120B, GROQ_QWEN, CLOUDFLARE_GPT_OSS_120B),
    # A run asks several times within a minute, so it often needs more than one of these.
    "run_agent": (GROQ_GPT_OSS_120B, GROQ_QWEN, CLOUDFLARE_GPT_OSS_120B),
    # Once a day for each person. Nobody waits for it, so the one that can only write a
    # little at a time comes last.
    "pick_jobs": (GROQ_GPT_OSS_120B, CLOUDFLARE_GPT_OSS_120B, GROQ_QWEN),
    # One small question before each run, for small models.
    "check_goal": (GROQ_GPT_OSS_20B, CLOUDFLARE_GEMMA),
    # What a certificate is and who it's from, when our rules can't tell.
    "read_attachment": (GROQ_GPT_OSS_20B, CLOUDFLARE_GEMMA),
    # A letter or an answer to a form. Qwen writes the way people do, in two seconds. At Groq it
    # can write one letter a minute, so Cloudflare's copy takes the second draft. The next one
    # lists facts unless it thinks for longer.
    "write_text": (
        GROQ_QWEN,
        CLOUDFLARE_QWEN,
        thinking(GROQ_GPT_OSS_120B, "medium", needs=3_000),
        CLOUDFLARE_GPT_OSS_120B,
    ),
    # Sentences of a letter that failed a check. Whoever wrote them corrects them, because the
    # other one's sound like a report.
    "fix_letter": (
        GROQ_QWEN,
        CLOUDFLARE_QWEN,
        thinking(GROQ_GPT_OSS_120B, "low", needs=700),
        CLOUDFLARE_GPT_OSS_120B,
    ),
    # What to change in a CV, and the wordings that failed a check. The first one is better at
    # doing what it's told.
    "suggest_cv": (GROQ_GPT_OSS_120B, GROQ_QWEN, CLOUDFLARE_GPT_OSS_120B),
    "fix_cv": (GROQ_GPT_OSS_120B, GROQ_QWEN, CLOUDFLARE_GPT_OSS_120B),
    # Questions for an interview, and what to say about an answer to one. Both have to sound
    # like a person who's curious, and someone is waiting.
    "word_questions": (GROQ_QWEN, GROQ_GPT_OSS_120B, CLOUDFLARE_GPT_OSS_120B),
    "coach_answer": (GROQ_QWEN, GROQ_GPT_OSS_120B, CLOUDFLARE_GPT_OSS_120B),
    # The two that can see. An ad is often longer than what the second one writes in a minute.
    "read_picture": (CLOUDFLARE_GEMMA, GROQ_QWEN),
}
# Vectors from two models can't be compared with each other, so there's no second choice
# here. The first one is used for the scores, because it did better on the first 40 ratings.
# The other one is there to check that again when more people have rated jobs.
EMBEDDERS: tuple[Embedder, ...] = (BGE_M3, EMBEDDINGGEMMA)
# The larger one makes fewer mistakes with accents, and it's nearly as fast.
LISTENERS: tuple[Model, ...] = (GROQ_WHISPER, GROQ_WHISPER_TURBO, CLOUDFLARE_WHISPER)
REST_AFTER_REFUSED_TEXTS = timedelta(minutes=15)
# With less time than this, there's no point in asking.
SOONEST_ANSWER = 5.0
# Their clocks aren't ours.
_A_MOMENT = 0.3


@dataclass(frozen=True)
class Answer[T]:
    value: T
    model: Model
    input_tokens: int = 0
    output_tokens: int = 0
    milliseconds: int = 0
    # Why their own model didn't answer, for the person to read, when another one had to.
    instead: str | None = None


class Question(TypedDict):
    """What to ask, and how."""

    system: str
    user: str
    max_output: int
    min_output: int
    user_id: NotRequired[uuid.UUID | None]
    # Others than the usual ones for the purpose.
    models: NotRequired[tuple[Model, ...] | None]
    temperature: NotRequired[float]
    # How long all of them may take together.
    seconds: NotRequired[float]
    # How long to wait for a model that says when it's free again, instead of asking the next.
    patience: NotRequired[float]
    # What it's about, for models that can see.
    pictures: NotRequired[Sequence[Picture]]


class NoModelAvailable(Exception):
    """Every model on the list is missing, busy or failing right now."""

    def __init__(self, *, configured: bool, retry_at: datetime | None = None) -> None:
        super().__init__("No model could answer")
        self.configured = configured
        # When the first of them should take questions again, if any said so.
        self.retry_at = retry_at


def only(purpose: Purpose, name: str | None, effort: str | None) -> tuple[Model, ...]:
    """The models for a purpose, to try them out: only those with `name` in their name, and
    with another effort than usual. None leaves things as they are."""
    models = [model for model in ROUTES[purpose] if name is None or name in model.label]
    return tuple(thinking(model, effort) if effort else model for model in models)


def estimate_tokens(text: str) -> int:
    """On the high side: English runs at about four characters a token, Finnish nearer three."""
    return len(text.encode()) // 3 + 1


async def ask[T: BaseModel](
    session: AsyncSession,
    settings: Settings,
    purpose: Purpose,
    *,
    answer: type[T],
    **question: Unpack[Question],
) -> Answer[T]:
    """Ask the models for this purpose in turn until one gives a valid answer.

    Commits the session: a model can take half a minute, and we don't hold a database
    connection that long.
    """
    schema = strict_schema(answer)
    return await _ask(
        session, settings, purpose, schema, lambda text: read_answer(text, answer), **question
    )


async def ask_for_text(
    session: AsyncSession, settings: Settings, purpose: Purpose, **question: Unpack[Question]
) -> Answer[str]:
    """The same for plain text. Models write better there than inside JSON. Commits."""
    return await _ask(session, settings, purpose, None, read_text, **question)


async def _ask[T](
    session: AsyncSession,
    settings: Settings,
    purpose: Purpose,
    schema: dict[str, Any] | None,
    read: Callable[[str], T],
    *,
    system: str,
    user: str,
    max_output: int,
    min_output: int,
    user_id: uuid.UUID | None = None,
    models: tuple[Model, ...] | None = None,
    temperature: float = 0,
    seconds: float = math.inf,
    patience: float = 0,
    pictures: Sequence[Picture] = (),
) -> Answer[T]:
    ends = time.monotonic() + seconds
    candidates = [
        model
        for model in models or ROUTES[purpose]
        if can_ask(settings, model) and len(pictures) <= model.pictures
    ]
    if not candidates:
        raise NoModelAvailable(configured=False)
    prompt_tokens = estimate_tokens(f"{system}{user}{schema or ''}")
    prompt_tokens += PICTURE_TOKENS * len(pictures)
    resting = await models_at_rest(session, user_id)
    await session.commit()
    comes_back: list[datetime] = []
    instead: str | None = None
    # A model that's only busy for a moment stands here twice.
    line = list(candidates)
    waited: set[Model] = set()
    while line:
        model = line.pop(0)
        if until := resting.pop((model.provider, model.name), None):
            wait = max((until - datetime.now(UTC)).total_seconds(), 0) + _A_MOMENT
            left = ends - time.monotonic() - wait
            if model in waited or wait > patience or left < SOONEST_ANSWER:
                comes_back.append(until)
                if model.is_own:
                    instead = instead or in_words(model.title, "busy")
                continue
            waited.add(model)
            await asyncio.sleep(wait)
        room = _room(model, prompt_tokens, max_output)
        started = time.monotonic()
        if room < max(min_output, model.needs) or ends - started < SOONEST_ANSWER:
            continue
        reply: Reply | None = None
        failure: ModelError | None = None
        value: T | None = None
        try:
            async with httpx.AsyncClient(timeout=_timeout(ends - started)) as client:
                reply = await complete(
                    client, settings, model, system=system, user=user, schema=schema,
                    max_output=room, temperature=temperature, pictures=pictures,
                )  # fmt: skip
            value = read(reply.text)
        except ModelError as exc:
            failure = exc
        except ValueError as exc:
            failure = ModelError("bad_answer", str(exc))
        session.add(
            call_made(
                purpose, model, started, user_id=user_id, failure=failure,
                input_tokens=reply.input_tokens if reply else 0,
                output_tokens=reply.output_tokens if reply else 0,
            )
        )  # fmt: skip
        await session.commit()
        if value is not None:
            assert reply is not None
            took = round((time.monotonic() - started) * 1000)
            return Answer(value, model, reply.input_tokens, reply.output_tokens, took, instead)
        assert failure is not None
        log.warning("%s: %s gave no answer (%s)", purpose, model.label, failure.status)
        if model.is_own:
            instead = in_words(model.title, trouble_with(failure.status, str(failure)))
        if failure.retry_at is not None:
            resting[model.provider, model.name] = failure.retry_at
            line.insert(0, model)
    raise NoModelAvailable(configured=True, retry_at=min(comes_back, default=None))


def _room(model: Model, prompt_tokens: int, max_output: int) -> int:
    """How long an answer can be."""
    room = min(max_output, model.answer_limit or max_output)
    return room if model.request_limit is None else min(room, model.request_limit - prompt_tokens)


async def first_free(
    session: AsyncSession,
    settings: Settings,
    models: Iterable[Model],
    prompt: str,
    *,
    max_output: int,
    min_output: int,
    user_id: uuid.UUID | None = None,
) -> Model | None:
    """Who would answer this right now."""
    resting = await models_at_rest(session, user_id)
    tokens = estimate_tokens(prompt)
    for model in models:
        room = _room(model, tokens, max_output)
        if (
            can_ask(settings, model)
            and (model.provider, model.name) not in resting
            and room >= max(min_output, model.needs)
        ):
            return model
    return None


def _timeout(seconds: float) -> httpx.Timeout:
    return httpx.Timeout(min(seconds, TIMEOUT.read or seconds), connect=TIMEOUT.connect)


async def make_vectors(
    session: AsyncSession,
    settings: Settings,
    purpose: EmbeddingPurpose,
    model: Embedder,
    texts: list[str],
    *,
    user_id: uuid.UUID | None = None,
) -> Embeddings:
    """A vector for each text. Commits the session before it asks, as `ask` does."""
    if not is_configured(settings, "cloudflare"):
        raise NoModelAvailable(configured=False)
    until = (await models_at_rest(session)).get(("cloudflare", model.name))
    await session.commit()
    if until:
        raise NoModelAvailable(configured=True, retry_at=until)
    started = time.monotonic()
    failure: ModelError | None = None
    found: Embeddings | None = None
    async with httpx.AsyncClient(timeout=TIMEOUT) as client:
        try:
            found = await embed(client, settings, model, texts)
        except ModelError as exc:
            failure = exc
    retry_at: datetime | None = None
    if failure:
        # The scheduler would send the same texts again a minute later.
        retry_at = failure.retry_at or datetime.now(UTC) + REST_AFTER_REFUSED_TEXTS
    row = call_made(
        purpose, model, started, user_id=user_id, failure=failure,
        input_tokens=found.input_tokens if found else 0,
    )  # fmt: skip
    row.retry_at = retry_at
    session.add(row)
    await session.commit()
    if found is None:
        assert failure is not None
        log.warning("%s: %s gave no vectors (%s)", purpose, model.label, failure.status)
        raise NoModelAvailable(configured=True, retry_at=retry_at)
    return found


async def listen(
    session: AsyncSession,
    settings: Settings,
    purpose: HearingPurpose,
    recording: Recording,
    *,
    language: str,
    hint: str,
    user_id: uuid.UUID | None,
    seconds: float,
) -> Answer[Heard]:
    """What someone says in a recording. Commits the session before it asks, as `ask` does."""
    ends = time.monotonic() + seconds
    candidates = [model for model in LISTENERS if is_configured(settings, model.provider)]
    if not candidates:
        raise NoModelAvailable(configured=False)
    resting = await models_at_rest(session)
    await session.commit()
    comes_back: list[datetime] = []
    for model in candidates:
        if until := resting.get((model.provider, model.name)):
            comes_back.append(until)
            continue
        started = time.monotonic()
        if ends - started < SOONEST_ANSWER:
            break
        failure: ModelError | None = None
        heard: Heard | None = None
        async with httpx.AsyncClient(timeout=_timeout(ends - started)) as client:
            try:
                heard = await transcribe(
                    client, settings, model, recording, language=language, hint=hint
                )
            except ModelError as exc:
                failure = exc
        session.add(call_made(purpose, model, started, user_id=user_id, failure=failure))
        await session.commit()
        if heard is not None:
            took = round((time.monotonic() - started) * 1000)
            return Answer(heard, model, milliseconds=took)
        assert failure is not None
        log.warning("%s: %s heard nothing (%s)", purpose, model.label, failure.status)
        if failure.retry_at is not None:
            comes_back.append(failure.retry_at)
    raise NoModelAvailable(configured=True, retry_at=min(comes_back, default=None))


def call_made(
    purpose: Purpose | EmbeddingPurpose | HearingPurpose,
    model: Model | Embedder,
    started: float,
    *,
    user_id: uuid.UUID | None,
    failure: ModelError | None = None,
    input_tokens: int = 0,
    output_tokens: int = 0,
) -> ModelCall:
    """A row for the log of model calls. `started` is what `time.monotonic()` said before it."""
    return ModelCall(
        user_id=user_id,
        purpose=purpose,
        provider=model.provider if isinstance(model, Model) else "cloudflare",
        model=model.name,
        status=failure.status if failure else "ok",
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        milliseconds=round((time.monotonic() - started) * 1000),
        error=str(failure)[:500] if failure else None,
        retry_at=failure.retry_at if failure else None,
    )


async def models_at_rest(
    session: AsyncSession, user_id: uuid.UUID | None = None
) -> dict[tuple[str, str], datetime]:
    """Models to leave alone, and until when. An own one only rests for the person whose account
    it was."""
    rows = await session.execute(
        select(ModelCall.provider, ModelCall.model, func.max(ModelCall.retry_at))
        .where(
            ModelCall.retry_at > datetime.now(UTC),
            or_(ModelCall.provider != "openrouter", ModelCall.user_id == user_id),
        )
        .group_by(ModelCall.provider, ModelCall.model)
    )
    return {(provider, model): until for provider, model, until in rows if until}
