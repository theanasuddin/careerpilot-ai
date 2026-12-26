"""OpenRouter as the app sees it: its list of models, and someone's account with one picked."""

import uuid
from typing import Any

from pydantic import SecretStr
from sqlalchemy.ext.asyncio import AsyncSession

from landswell.core.config import Settings
from landswell.db import repositories
from landswell.llm import own
from landswell.llm.catalog import Kind
from landswell.llm.own import Chosen

API = "https://openrouter.ai/api/v1"
CHAT = f"{API}/chat/completions"
KEY = "sk-or-v1-made-up-for-the-tests"
SONNET = Chosen(
    name="anthropic/claude-sonnet-5.6", title="Claude Sonnet 5.6", own=True, effort="low",
    warm=False, only=("amazon-bedrock",),
)  # fmt: skip


def row(
    name: str = "anthropic/claude-sonnet-5.6",
    title: str = "Anthropic: Claude Sonnet 5.6",
    price: tuple[float, float] = (2, 10),
    index: float | None = 59.2,
    **more: Any,
) -> dict[str, Any]:
    """One model of the list. `price` is in dollars for a million tokens, and theirs for one."""
    reads, writes = price
    return {
        "id": name,
        "canonical_slug": name,
        "name": title,
        "created": 1_797_000_000,
        "context_length": 1_000_000,
        "architecture": {"input_modalities": ["text", "image"], "output_modalities": ["text"]},
        "pricing": {
            "prompt": f"{reads / 1_000_000:.10f}",
            "completion": f"{writes / 1_000_000:.10f}",
            "web_search": "0.01",
        },
        "top_provider": {"context_length": 1_000_000, "max_completion_tokens": 128_000},
        "supported_parameters": ["max_tokens", "reasoning", "structured_outputs", "tools"],
        "reasoning": {"mandatory": True, "supported_efforts": ["max", "high", "medium", "low"]},
        "benchmarks": {"artificial_analysis": {"intelligence_index": index}},
        "expiration_date": None,
    } | more


FLASH = row(
    "deepseek/deepseek-v4.1-flash-1214", "DeepSeek: DeepSeek V4.1 Flash 1214", (0.15, 0.6), 40,
    supported_parameters=["max_tokens", "structured_outputs", "temperature", "tools"],
    reasoning={"mandatory": False, "supported_efforts": ["high", "none"]},
)  # fmt: skip
GEMMA = row(
    "google/gemma-4-31b-it:free", "Google: Gemma 4 31B (free)", (0, 0), None,
    supported_parameters=["structured_outputs", "temperature", "tools"], reasoning=None,
)  # fmt: skip
ROWS = [row(), FLASH, GEMMA]


def place(model: str, tag: str, holds_on: bool | None = False) -> dict[str, Any]:
    """One of those who run a model. `holds_on` is whether it does so to questions, to look for
    misuse."""
    return {
        "name": f"{tag} | {model}", "model_id": model, "tag": tag, "provider_name": tag,
        "context_length": 1_000_000, "status": 0,
    } | ({} if holds_on is None else {"safety_retention": holds_on})  # fmt: skip


PLACES = [
    place(SONNET.name, "anthropic", True),
    place(SONNET.name, "amazon-bedrock/eu-west-1"),
    place(FLASH["id"], "deepinfra/fp8"),
    place(GEMMA["id"], "google-vertex/global"),
]


async def connected(
    session: AsyncSession,
    settings: Settings,
    user_id: uuid.UUID,
    *kinds: Kind,
    picked: Chosen = SONNET,
) -> None:
    """Their account, and a model picked for these kinds of work."""
    await repositories.get_or_create_profile(session, user_id, None)
    await own.connect(session, settings, user_id, SecretStr(KEY))
    for kind in kinds:
        await own.choose(session, user_id, kind, picked)
