"""Picks a model for a question, and the next one when it can't answer.

Free plans run out during a day, so each kind of question has a short list of models in
order of preference. A model that said "too many requests" is left alone until the time it
named, which the `model_calls` table remembers for every running copy of the API.
"""

import logging
import time
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Literal

import httpx
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from careerpilot.core.config import Settings
from careerpilot.db.models import ModelCall
from careerpilot.llm.providers import (
    BGE_M3,
    CLOUDFLARE_GEMMA,
    CLOUDFLARE_GPT_OSS_120B,
    EMBEDDINGGEMMA,
    GROQ_GPT_OSS_20B,
    GROQ_GPT_OSS_120B,
    GROQ_QWEN,
    TIMEOUT,
    CallStatus,
    Embedder,
    Embeddings,
    Model,
    ModelError,
    Reply,
    complete,
    embed,
    is_configured,
)
from careerpilot.llm.schema import read_answer, strict_schema

log = logging.getLogger(__name__)

Purpose = Literal["read_cv", "english_ad", "explain_match"]
EmbeddingPurpose = Literal["embed_ads", "embed_profile"]

ROUTES: dict[Purpose, tuple[Model, ...]] = {
    # The best reader first. Cloudflare takes long CVs that don't fit Groq's minute.
    "read_cv": (GROQ_GPT_OSS_120B, GROQ_QWEN, CLOUDFLARE_GPT_OSS_120B),
    # Ads are public and there are more of them, so they leave Groq's best model alone.
    "english_ad": (CLOUDFLARE_GEMMA, GROQ_GPT_OSS_20B),
    # Someone is waiting for these, and Groq answers in a few seconds.
    "explain_match": (GROQ_GPT_OSS_120B, GROQ_QWEN, CLOUDFLARE_GPT_OSS_120B),
}
# Vectors from two models can't be compared with each other, so there's no second choice
# here. The first one is used for the scores, because it did better on the first 40 ratings.
# The other one is there to check that again when more people have rated jobs.
EMBEDDERS: tuple[Embedder, ...] = (BGE_M3, EMBEDDINGGEMMA)
REST_AFTER_REFUSED_TEXTS = timedelta(minutes=15)


@dataclass(frozen=True)
class Answer[T]:
    value: T
    model: Model


class NoModelAvailable(Exception):
    """Every model on the list is missing, busy or failing right now."""

    def __init__(self, *, configured: bool, retry_at: datetime | None = None) -> None:
        super().__init__("No model could answer")
        self.configured = configured
        # When the first of them should take questions again, if any said so.
        self.retry_at = retry_at


def estimate_tokens(text: str) -> int:
    """On the high side: English runs at about four characters a token, Finnish nearer three."""
    return len(text.encode()) // 3 + 1


async def ask[T: BaseModel](
    session: AsyncSession,
    settings: Settings,
    purpose: Purpose,
    *,
    system: str,
    user: str,
    answer: type[T],
    max_output: int,
    min_output: int,
    user_id: uuid.UUID | None = None,
    models: tuple[Model, ...] | None = None,
) -> Answer[T]:
    """Ask the models for this purpose in turn until one gives a valid answer.

    Commits the session: a model can take half a minute, and we don't hold a database
    connection that long.
    """
    candidates = [
        model for model in models or ROUTES[purpose] if is_configured(settings, model.provider)
    ]
    if not candidates:
        raise NoModelAvailable(configured=False)
    schema = strict_schema(answer)
    prompt_tokens = estimate_tokens(f"{system}{user}{schema}")
    resting = await _resting(session)
    await session.commit()
    comes_back: list[datetime] = []
    async with httpx.AsyncClient(timeout=TIMEOUT) as client:
        for model in candidates:
            if until := resting.get((model.provider, model.name)):
                comes_back.append(until)
                continue
            room = max_output
            if model.request_limit is not None:
                room = min(max_output, model.request_limit - prompt_tokens)
                if room < min_output:
                    continue
            started = time.monotonic()
            reply: Reply | None = None
            failure: ModelError | None = None
            value: T | None = None
            try:
                reply = await complete(
                    client, settings, model, system=system, user=user, schema=schema,
                    max_output=room,
                )  # fmt: skip
                value = read_answer(reply.text, answer)
            except ModelError as exc:
                failure = exc
            except ValueError as exc:
                failure = ModelError("bad_answer", str(exc))
            status: CallStatus = failure.status if failure else "ok"
            session.add(
                ModelCall(
                    user_id=user_id,
                    purpose=purpose,
                    provider=model.provider,
                    model=model.name,
                    status=status,
                    input_tokens=reply.input_tokens if reply else 0,
                    output_tokens=reply.output_tokens if reply else 0,
                    milliseconds=round((time.monotonic() - started) * 1000),
                    error=str(failure)[:500] if failure else None,
                    retry_at=failure.retry_at if failure else None,
                )
            )
            await session.commit()
            if value is not None:
                return Answer(value, model)
            assert failure is not None
            log.warning("%s: %s gave no answer (%s)", purpose, model.label, status)
            if failure.retry_at is not None:
                comes_back.append(failure.retry_at)
    raise NoModelAvailable(configured=True, retry_at=min(comes_back, default=None))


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
    until = (await _resting(session)).get(("cloudflare", model.name))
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
    session.add(
        ModelCall(
            user_id=user_id,
            purpose=purpose,
            provider="cloudflare",
            model=model.name,
            status=failure.status if failure else "ok",
            input_tokens=found.input_tokens if found else 0,
            milliseconds=round((time.monotonic() - started) * 1000),
            error=str(failure)[:500] if failure else None,
            retry_at=retry_at,
        )
    )
    await session.commit()
    if found is None:
        assert failure is not None
        log.warning("%s: %s gave no vectors (%s)", purpose, model.label, failure.status)
        raise NoModelAvailable(configured=True, retry_at=retry_at)
    return found


async def _resting(session: AsyncSession) -> dict[tuple[str, str], datetime]:
    """Models to leave alone, and until when."""
    rows = await session.execute(
        select(ModelCall.provider, ModelCall.model, func.max(ModelCall.retry_at))
        .where(ModelCall.retry_at > datetime.now(UTC))
        .group_by(ModelCall.provider, ModelCall.model)
    )
    return {(provider, model): until for provider, model, until in rows if until}
