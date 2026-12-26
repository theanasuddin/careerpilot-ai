"""The models people can pick with an account of their own: which ones, and what's said of them."""

from collections.abc import Iterator
from datetime import date
from typing import Any

import httpx
import pytest
import respx

from landswell.core.config import Settings
from landswell.llm import catalog
from landswell.llm.catalog import (
    Catalog,
    Listed,
    best_for_its_price,
    best_free,
    read_row,
    strongest,
)
from landswell.llm.openrouter import OutOfReach, who_keeps_nothing
from tests.openrouter_helpers import API, FLASH, GEMMA, PLACES, ROWS, SONNET, place, row

TODAY = date(2026, 12, 26)


def listed(**values: Any) -> Listed:
    found = read_row(row(**values), TODAY)
    assert found is not None
    return found


def test_what_is_said_of_a_model() -> None:
    sonnet = listed()
    assert (sonnet.title, sonnet.maker) == ("Claude Sonnet 5.6", "Anthropic")
    assert (sonnet.to_read, sonnet.to_write, sonnet.strength) == (2, 10, 59)
    assert (sonnet.effort, sonnet.warm, sonnet.free) == ("low", False, False)
    # 6,000 tokens to read and 3,000 to write.
    assert sonnet.costs("writing") == pytest.approx(0.042)
    assert sonnet.costs("interview") < sonnet.costs("cv") < sonnet.costs("agent")


def test_a_free_one_that_never_thinks() -> None:
    gemma = read_row(GEMMA, TODAY)
    assert gemma is not None
    assert (gemma.title, gemma.maker) == ("Gemma 4 31B", "Google")
    assert (gemma.free, gemma.strength, gemma.effort, gemma.warm) == (True, None, None, True)


@pytest.mark.parametrize(
    ("thinking", "effort"),
    [
        ({"mandatory": False, "supported_efforts": ["high", "medium", "minimal"]}, "minimal"),
        ({"mandatory": True, "supported_efforts": ["max", "high"]}, "high"),
        # It can only be told not to.
        ({"mandatory": False}, "none"),
        ({"mandatory": False, "supported_efforts": ["none"]}, "none"),
    ],
)
def test_it_thinks_as_little_as_it_can(thinking: dict[str, Any], effort: str) -> None:
    assert listed(reasoning=thinking).effort == effort


@pytest.mark.parametrize(
    "values",
    [
        {"name": "anthropic/claude-sonnet-5.6:batch"},
        {"name": "moonshotai/kimi-k3.1-pro:tee"},
        {"supported_parameters": ["max_tokens", "tools"]},
        {"supported_parameters": ["max_tokens", "structured_outputs"]},
        {"architecture": {"output_modalities": ["text", "image"]}},
        {"context_length": 32_000},
        {"expiration_date": "2027-01-04"},
        {"pricing": {"prompt": "-1", "completion": "-1"}},
        {"pricing": {}},
        # It thinks as long as it likes, so nobody can say what a letter costs.
        {"reasoning": {"mandatory": True}},
        {"id": None},
    ],
)
def test_models_that_are_not_offered(values: dict[str, Any]) -> None:
    assert read_row(row(**values), TODAY) is None


def test_one_that_leaves_in_spring_is_still_offered() -> None:
    assert listed(expiration_date="2027-04-01").title == "Claude Sonnet 5.6"


def test_two_worth_a_look() -> None:
    models = [each for each in (read_row(one, TODAY) for one in ROWS) if each]
    first, cheap = strongest(models), best_for_its_price(models)
    assert first and first.title == "Claude Sonnet 5.6"
    assert cheap and cheap.title == "DeepSeek V4.1 Flash 1214"
    assert strongest([]) is None and best_for_its_price([]) is None
    # Nobody has tested the free one.
    assert strongest(models[2:]) is None


# Whom to ask


def places_are(*rows: dict[str, Any]) -> respx.Route:
    answer = httpx.Response(200, json={"data": list(rows)})
    return respx.get(f"{API}/endpoints/zdr").mock(return_value=answer)


@respx.mock
async def test_who_never_holds_on_to_a_question(settings: Settings) -> None:
    places_are(
        *PLACES,
        place("a/b", "mistral/eu"),
        place("a/b", "mistral/us", True),
        place("a/b", "deepinfra/fp8"),
        place("a/b", "deepinfra/fp8/flex"),
        # The same place twice: once is enough.
        place("a/b", "together", True),
        place("a/b", "together"),
        # It wouldn't work for the agent there.
        place("a/b", "phala") | {"supported_parameters": ["structured_outputs"]},
        place("c/d", "openai", True),
        # They don't say.
        place("e/f", "somebody", None),
        {"tag": "odd"},
    )
    assert await who_keeps_nothing(settings) == {
        SONNET.name: ("amazon-bedrock",),
        FLASH["id"]: ("deepinfra",),
        GEMMA["id"]: ("google-vertex",),
        "a/b": ("mistral/eu", "deepinfra"),
        "c/d": (),
    }
    places_are(place("e/f", "somebody", None))
    assert await who_keeps_nothing(settings) is None


@respx.mock
async def test_models_that_only_others_run_are_not_offered(
    settings: Settings, clock: list[float]
) -> None:
    respx.get(f"{API}/models").mock(return_value=httpx.Response(200, json={"data": ROWS}))
    places_are(*PLACES[:3], place(GEMMA["id"], "google-vertex/global", True))
    offered = Catalog(settings)

    found = {each.title: each.only for each in await offered.models()}

    assert found == {
        "Claude Sonnet 5.6": ("amazon-bedrock",),
        "DeepSeek V4.1 Flash 1214": ("deepinfra",),
    }
    # An hour later they don't say, so it's still what they said last.
    respx.get(f"{API}/endpoints/zdr").mock(return_value=httpx.Response(503))
    clock[0] += 3_601
    assert {each.title: each.only for each in await offered.models()} == found


@respx.mock
@pytest.mark.parametrize(
    "places",
    [
        [place(each["id"], "somebody", None) for each in ROWS],
        # The other list has names that we don't know.
        [place(f"{each['id']}-20261214", "somebody") for each in ROWS],
        [],
    ],
)
async def test_when_nobody_says_who_holds_on_to_questions(
    settings: Settings, places: list[dict[str, Any]]
) -> None:
    respx.get(f"{API}/models").mock(return_value=httpx.Response(200, json={"data": ROWS}))
    places_are(*places)
    assert [each.only for each in await Catalog(settings).models()] == [(), (), ()]


# The list


@pytest.fixture
def clock(monkeypatch: pytest.MonkeyPatch) -> Iterator[list[float]]:
    now = [1_000.0]
    monkeypatch.setattr(catalog.time, "monotonic", lambda: now[0])
    yield now


@respx.mock
async def test_the_list_is_asked_for_once_an_hour(settings: Settings, clock: list[float]) -> None:
    route = respx.get(f"{API}/models").mock(
        return_value=httpx.Response(200, json={"data": [GEMMA, FLASH, row(), {"id": "?"}, "odd"]})
    )
    places_are(*PLACES)
    offered = Catalog(settings)

    names = [each.title for each in await offered.models()]

    assert names == ["Claude Sonnet 5.6", "DeepSeek V4.1 Flash 1214", "Gemma 4 31B"]
    asked = route.calls.last.request
    # Only those that keep nothing at all, and nobody has to say who asks.
    assert dict(asked.url.params)["zdr"] == "strict" and "authorization" not in asked.headers
    assert await offered.find("google/gemma-4-31b-it:free") and not await offered.find("x/y")
    assert route.call_count == 1
    clock[0] += 3_601
    await offered.models()
    assert route.call_count == 2


@respx.mock
@pytest.mark.parametrize(
    "answer",
    [
        httpx.Response(503),
        httpx.Response(403, json={"error": {"message": "Not from here"}}),
        httpx.Response(200, text="<html>"),
        httpx.Response(200, json={"data": []}),
        httpx.ConnectError("No route"),
    ],
)
async def test_an_old_list_is_better_than_none(
    settings: Settings, clock: list[float], answer: httpx.Response | Exception
) -> None:
    route = respx.get(f"{API}/models").mock(
        side_effect=[answer, httpx.Response(200, json={"data": ROWS}), answer, answer]
    )
    places_are(*PLACES)
    offered = Catalog(settings)
    with pytest.raises(OutOfReach):
        await offered.models()

    there = await offered.models()
    clock[0] += 3_601

    assert await offered.models() == there
    # It isn't asked again right away.
    assert await offered.models() == there and route.call_count == 3
    clock[0] += 301
    assert await offered.models() == there and route.call_count == 4


@respx.mock
async def test_the_free_one_is_as_strong_as_the_one_it_is(settings: Settings) -> None:
    paid = row("z-ai/glm-5.3", "Z.ai: GLM 5.3", (0.6, 2), 48)
    free = row("z-ai/glm-5.3:free", "Z.ai: GLM 5.3 (free)", (0, 0), None)
    respx.get(f"{API}/models").mock(
        return_value=httpx.Response(200, json={"data": [GEMMA, free, row(), paid]})
    )
    places_are(*PLACES, place(paid["id"], "z-ai"), place(free["id"], "z-ai"))

    models = await Catalog(settings).models()

    assert [(each.name, each.strength) for each in models] == [
        ("anthropic/claude-sonnet-5.6", 59), ("z-ai/glm-5.3:free", 48), ("z-ai/glm-5.3", 48),
        ("google/gemma-4-31b-it:free", None),
    ]  # fmt: skip
    assert (best := best_free(models)) and best.name == free["id"]
    # One that nobody has measured is better than none.
    assert (best := best_free(models[-1:])) and best.name == GEMMA["id"]
    assert best_free(models[:1]) is None
