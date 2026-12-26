"""The models that people can choose from with an account of their own.

OpenRouter lists hundreds. Here are the ones that can do what the app asks of them, with what
someone needs to choose: who makes it, how strong it is, and about what a letter costs. How to
ask it is kept along with the choice, so nobody waits for the list when a letter is written.
"""

import asyncio
import logging
import time
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime, timedelta
from typing import Any, Literal, get_args

from pydantic import BaseModel, ValidationError

from landswell.core.config import Settings
from landswell.llm.openrouter import OutOfReach, list_models, who_keeps_nothing

log = logging.getLogger(__name__)

# What someone chooses a model for.
Kind = Literal["writing", "cv", "interview", "agent"]
KINDS: tuple[Kind, ...] = get_args(Kind)
# About how much a model reads and writes for one of them, thinking included, in tokens: a letter
# with two rounds of corrections, the suggestions for one CV, the remarks on one practised answer,
# and a longer goal for the agent. What's read was measured with real ads.
TAKES: dict[Kind, tuple[int, int]] = {
    "writing": (6_000, 3_000),
    "cv": (3_500, 3_000),
    "interview": (1_000, 700),
    "agent": (25_000, 3_000),
}
# A little thought is enough for all of these, and it's what makes strong models slow and dear.
_THINKS_LITTLE = ("low", "minimal", "medium", "high", "xhigh", "max")
# Prices change every day, but not by the minute.
KEPT_FOR = 60 * 60
# A question to the agent has the whole run in it.
_SHORTEST_MEMORY = 60_000
_LEAVES_SOON = timedelta(days=14)


@dataclass(frozen=True)
class Listed:
    # "anthropic/claude-sonnet-5.6"
    name: str
    title: str
    maker: str
    # Dollars for a million tokens.
    to_read: float
    to_write: float
    # From 0 to 100: how it does in tests of knowledge, science and code.
    strength: int | None
    # How hard to have it think: one of OpenRouter's words, "none" when it can only be told not
    # to, and None when it never does.
    effort: str | None
    # Whether it takes a temperature.
    warm: bool
    # Who may answer, in OpenRouter's words: only those that never hold on to a question. Empty
    # when OpenRouter doesn't say who does.
    only: tuple[str, ...] = ()

    @property
    def free(self) -> bool:
        return self.to_read == self.to_write == 0

    def costs(self, kind: Kind) -> float:
        """About how many dollars."""
        reads, writes = TAKES[kind]
        return (reads * self.to_read + writes * self.to_write) / 1_000_000


class _Pricing(BaseModel):
    prompt: float
    completion: float


class _Thinking(BaseModel):
    mandatory: bool = False
    supported_efforts: list[str] | None = None


class _Index(BaseModel):
    intelligence_index: float | None = None


class _Benchmarks(BaseModel):
    artificial_analysis: _Index | None = None


class _Architecture(BaseModel):
    output_modalities: list[str] = ["text"]


class _Row(BaseModel):
    id: str
    name: str
    pricing: _Pricing
    context_length: int | None = None
    supported_parameters: list[str] = []
    reasoning: _Thinking | None = None
    benchmarks: _Benchmarks | None = None
    architecture: _Architecture | None = None
    expiration_date: datetime | date | None = None


def read_row(row: dict[str, Any], today: date) -> Listed | None:
    """A model from their list, if it's one to offer."""
    try:
        found = _Row.model_validate(row)
    except ValidationError:
        return None
    maker, _, variant = found.id.partition(":")
    takes = set(found.supported_parameters)
    modalities = found.architecture.output_modalities if found.architecture else ["text"]
    thinking = found.reasoning
    if (
        # The others are the same models, in a hurry, in bulk or on special computers.
        variant not in ("", "free")
        or not {"structured_outputs", "tools"} <= takes
        or min(found.pricing.prompt, found.pricing.completion) < 0
        or (found.context_length or 0) < _SHORTEST_MEMORY
        or modalities != ["text"]
        or _leaves(found.expiration_date, today)
        # Nobody can say what one of those costs.
        or (thinking and thinking.mandatory and not thinking.supported_efforts)
    ):
        return None
    before, colon, after = found.name.partition(": ")
    index = found.benchmarks.artificial_analysis if found.benchmarks else None
    strength = index.intelligence_index if index else None
    return Listed(
        name=found.id,
        title=(after if colon else before).removesuffix(" (free)").strip(),
        maker=before.strip() if colon else maker.split("/")[0].capitalize(),
        to_read=round(found.pricing.prompt * 1_000_000, 4),
        to_write=round(found.pricing.completion * 1_000_000, 4),
        strength=None if strength is None else round(strength),
        effort=_effort(thinking),
        warm="temperature" in takes,
    )


def _leaves(when: datetime | date | None, today: date) -> bool:
    if when is None:
        return False
    return (when.date() if isinstance(when, datetime) else when) < today + _LEAVES_SOON


def _effort(thinking: _Thinking | None) -> str | None:
    if thinking is None:
        return None
    there = thinking.supported_efforts or []
    return next((effort for effort in _THINKS_LITTLE if effort in there), "none")


def strongest(models: Sequence[Listed]) -> Listed | None:
    known = [each for each in models if each.strength is not None]
    return max(known, key=lambda each: (each.strength or 0, -each.costs("writing")), default=None)


def best_for_its_price(models: Sequence[Listed]) -> Listed | None:
    """The strongest of those that cost a tenth of the very strongest."""
    if (first := strongest(models)) is None:
        return None
    most = first.costs("writing") / 10
    return strongest([each for each in models if not each.free and each.costs("writing") <= most])


def best_free(models: Sequence[Listed]) -> Listed | None:
    free = [each for each in models if each.free]
    return strongest(free) or next(iter(free), None)


class Catalog:
    """The list as it was within the last hour. One server asks for it once."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._models: tuple[Listed, ...] = ()
        self._to_ask: dict[str, tuple[str, ...]] | None = None
        self._until = 0.0
        self._asking = asyncio.Lock()

    async def models(self) -> tuple[Listed, ...]:
        """The strongest first. Raises OutOfReach when there has never been a list."""
        async with self._asking:
            if time.monotonic() >= self._until:
                try:
                    rows, to_ask = await asyncio.gather(
                        list_models(self._settings), self._whom_to_ask()
                    )
                    self._models = _in_order(rows, to_ask or {})
                except OutOfReach as exc:
                    log.warning("No list of models from OpenRouter: %s", exc)
                    if not self._models:
                        raise
                    # An old one is better than none. Try again in a few minutes.
                    self._until = time.monotonic() + KEPT_FOR / 12
                else:
                    self._until = time.monotonic() + KEPT_FOR
            return self._models

    async def _whom_to_ask(self) -> dict[str, tuple[str, ...]] | None:
        """As they say now, or else as they said last."""
        try:
            self._to_ask = await who_keeps_nothing(self._settings) or self._to_ask
        except OutOfReach as exc:
            log.warning("OpenRouter doesn't say who holds on to questions: %s", exc)
        return self._to_ask

    async def find(self, name: str) -> Listed | None:
        """Raises OutOfReach."""
        return next((each for each in await self.models() if each.name == name), None)


def _in_order(
    rows: Sequence[dict[str, Any]], to_ask: Mapping[str, tuple[str, ...]]
) -> tuple[Listed, ...]:
    today = datetime.now(UTC).date()
    found = [listed for row in rows if (listed := read_row(row, today))]
    if not found:
        raise OutOfReach("Nothing in the list that we could use")
    strict = [replace(each, only=to_ask[each.name]) for each in found if to_ask.get(each.name)]
    # Should the two lists ever name things differently, most would be gone.
    if len(strict) > len(found) / 2:
        found = strict
    elif to_ask:
        log.warning("Only %s of %s models are in both lists", len(strict), len(found))
    # The free one is the same model, and only the other one has been measured.
    strengths = {each.name: each.strength for each in found}
    found = [
        replace(each, strength=each.strength or strengths.get(each.name.removesuffix(":free")))
        for each in found
    ]
    return tuple(
        sorted(found, key=lambda each: (-(each.strength or 0), each.costs("writing"), each.title))
    )
