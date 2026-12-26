"""How much the language models did lately, for everyone together. It says nothing about who
asked them."""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from landswell.db.models import ModelCall
from landswell.llm.providers import (
    CLOUDFLARE_GEMMA,
    CLOUDFLARE_GPT_OSS_120B,
    CLOUDFLARE_QWEN,
    GROQ_GPT_OSS_20B,
    GROQ_GPT_OSS_120B,
    GROQ_QWEN,
    Model,
)
from landswell.llm.router import models_at_rest

# Groq counts by the last 24 hours too, not by the day.
LATELY = timedelta(hours=24)
MODELS = (
    GROQ_GPT_OSS_120B,
    GROQ_QWEN,
    GROQ_GPT_OSS_20B,
    CLOUDFLARE_GPT_OSS_120B,
    CLOUDFLARE_QWEN,
    CLOUDFLARE_GEMMA,
)


@dataclass(frozen=True)
class Use:
    model: Model
    questions: int
    tokens: int
    # How long an answer usually takes.
    seconds: float | None
    # When it takes questions again, if it's resting.
    back_at: datetime | None


async def use_of_models(session: AsyncSession, now: datetime | None = None) -> list[Use]:
    now = now or datetime.now(UTC)
    rows = await session.execute(
        select(
            ModelCall.provider,
            ModelCall.model,
            func.count(),
            func.sum(ModelCall.input_tokens + ModelCall.output_tokens),
            func.percentile_cont(0.5).within_group(ModelCall.milliseconds),
        )
        # The others were turned away before the model saw them.
        .where(ModelCall.created_at > now - LATELY, ModelCall.status.in_(("ok", "bad_answer")))
        .group_by(ModelCall.provider, ModelCall.model)
    )
    said = {(provider, name): numbers for provider, name, *numbers in rows}
    resting = await models_at_rest(session)
    found: list[Use] = []
    for model in MODELS:
        key = (model.provider, model.name)
        questions, tokens, milliseconds = said.get(key, (0, 0, None))
        seconds = None if milliseconds is None else round(milliseconds / 1000, 1)
        found.append(Use(model, questions, tokens, seconds, resting.get(key)))
    return found
