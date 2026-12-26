"""Choosing a model, and what happens when one is busy, broken or says something odd."""

import json
from collections.abc import AsyncIterator
from datetime import UTC, datetime, time, timedelta
from typing import Any, Literal

import httpx
import pytest
import respx
from fastapi import FastAPI
from pydantic import BaseModel
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from landswell.core.config import Settings
from landswell.db.models import ModelCall
from landswell.documents.reader import CvAnswer
from landswell.llm.providers import CLOUDFLARE_GEMMA, ModelError, Picture, complete
from landswell.llm.router import Answer, NoModelAvailable, Purpose, ask, ask_for_text
from landswell.llm.schema import read_answer, strict_schema
from tests.cv_helpers import CLOUDFLARE, GROQ, model_reply


class Colour(BaseModel):
    name: str
    shade: Literal["light", "dark"] | None = None
    tags: list[str] = []


GOOD = {"name": "red", "shade": None, "tags": []}


# Schemas and answers


def test_schemas_require_everything_and_allow_nothing_else() -> None:
    schema = strict_schema(CvAnswer)

    assert schema["additionalProperties"] is False
    assert set(schema["required"]) == set(schema["properties"])
    entry = schema["$defs"]["Entry"]
    assert entry["properties"]["organization"] == {"type": ["string", "null"]}
    assert set(entry["required"]) == set(entry["properties"])
    text = json.dumps(schema)
    for keyword in ("default", 'title": "', "maxLength", "pattern", "format"):
        assert keyword not in text


def test_an_optional_choice_keeps_its_values() -> None:
    shade = strict_schema(Colour)["properties"]["shade"]
    assert shade == {"anyOf": [{"enum": ["light", "dark"], "type": "string"}, {"type": "null"}]}


@pytest.mark.parametrize(
    "text",
    [
        '{"name": "red"}',
        '```json\n{"name": "red"}\n```',
        '<think>{"name": "blue"}</think>Here you go: {"name": "red"}',
    ],
)
def test_answers_can_come_wrapped(text: str) -> None:
    assert read_answer(text, Colour).name == "red"


@pytest.mark.parametrize("text", ["", "red", '{"name": ', '{"shade": "light"}', '{"name": 3}'])
def test_wrong_answers_are_errors(text: str) -> None:
    with pytest.raises(ValueError):
        read_answer(text, Colour)


# The router


@pytest.fixture
async def session(db: None, app: FastAPI) -> AsyncIterator[AsyncSession]:
    async with app.state.sessionmaker() as session:
        yield session


async def question(
    session: AsyncSession, settings: Settings, user: str = "?", min_output: int = 1_000
) -> Answer[Colour]:
    return await ask(
        session,
        settings,
        "explain_match",
        system="Name a colour.",
        user=user,
        answer=Colour,
        max_output=4_000,
        min_output=min_output,
        temperature=0.5,
    )


async def calls(session: AsyncSession) -> list[tuple[str, str]]:
    rows = await session.scalars(select(ModelCall).order_by(ModelCall.id))
    return [(row.model, row.status) for row in rows]


@pytest.mark.db
@respx.mock
async def test_the_first_model_answers(session: AsyncSession, settings: Settings) -> None:
    route = respx.post(GROQ).mock(return_value=model_reply(GOOD))

    answer = await question(session, settings)

    assert answer.value.name == "red"
    assert answer.model.label == "gpt-oss-120b on Groq"
    request = route.calls.last.request
    assert request.headers["Authorization"] == "Bearer test-groq-key"
    body = json.loads(request.content)
    assert body["model"] == "openai/gpt-oss-120b"
    assert body["response_format"]["json_schema"]["strict"] is True
    assert (body["max_completion_tokens"], body["temperature"]) == (4_000, 0.5)
    call = (await session.scalars(select(ModelCall))).one()
    assert (call.status, call.input_tokens, call.output_tokens) == ("ok", 1500, 700)


@pytest.mark.db
@respx.mock
async def test_a_busy_model_is_left_alone_until_it_said(
    session: AsyncSession, settings: Settings
) -> None:
    respx.post(GROQ).mock(
        side_effect=[
            httpx.Response(
                429, headers={"retry-after": "120"}, json={"error": {"message": "slow"}}
            ),
            model_reply(GOOD),
            model_reply(GOOD),
        ]
    )

    first = await question(session, settings)
    second = await question(session, settings)

    assert first.model.label == second.model.label == "qwen3.8-27b on Groq"
    assert await calls(session) == [
        ("openai/gpt-oss-120b", "rate_limited"),
        ("qwen/qwen3.8-27b", "ok"),
        ("qwen/qwen3.8-27b", "ok"),
    ]


@pytest.mark.db
@respx.mock
async def test_cloudflare_answers_when_groq_cannot(
    session: AsyncSession, settings: Settings
) -> None:
    respx.post(GROQ).mock(side_effect=httpx.ReadTimeout("slow"))
    route = respx.post(CLOUDFLARE).mock(
        side_effect=[
            httpx.Response(400, json={"errors": [{"code": 5006, "message": "no schemas here"}]}),
            model_reply("Sure! " + json.dumps(GOOD)),
        ]
    )

    answer = await question(session, settings)

    assert answer.model.label == "gpt-oss-120b on Cloudflare"
    first, second = (json.loads(call.request.content) for call in route.calls)
    assert "response_format" in first
    assert "response_format" not in second
    assert '"additionalProperties":false' in second["messages"][0]["content"]
    assert second["max_tokens"] == 4_000


@pytest.mark.db
@respx.mock
@pytest.mark.parametrize(
    "bad",
    [
        model_reply("I can't do that."),
        model_reply(GOOD, finish_reason="length"),
        httpx.Response(200, json={"choices": []}),
        httpx.Response(200, text="<html>"),
        httpx.Response(413, json={"error": {"message": "too large"}}),
        httpx.Response(503, text="down"),
        httpx.Response(401, json={"error": {"message": "bad key"}}),
    ],
)
async def test_any_failure_moves_on_to_the_next_model(
    session: AsyncSession, settings: Settings, bad: httpx.Response
) -> None:
    respx.post(GROQ).mock(side_effect=[bad, model_reply(GOOD)])

    assert (await question(session, settings)).model.label == "qwen3.8-27b on Groq"


@respx.mock
async def test_an_answer_that_was_cut_off_is_not_asked_for_twice(settings: Settings) -> None:
    route = respx.post(CLOUDFLARE).mock(
        return_value=model_reply('{"name": "re', finish_reason="length")
    )

    async with httpx.AsyncClient() as client:
        with pytest.raises(ModelError, match="cut off"):
            await complete(
                client,
                settings,
                CLOUDFLARE_GEMMA,
                system="Name a colour.",
                user="?",
                schema=strict_schema(Colour),
                max_output=500,
            )

    assert route.call_count == 1
    sent = json.loads(route.calls.last.request.content)
    assert sent["chat_template_kwargs"] == {"enable_thinking": False}


@pytest.mark.db
@respx.mock
@pytest.mark.parametrize(
    "used_up",
    [
        # The first is from the docs, and the second is what they send.
        {"code": 3036, "message": "Account limited"},
        {"code": 4006, "message": "AiError: you have used up your daily free allocation of 10,000"},
    ],
)
async def test_when_all_are_busy_we_know_when_to_come_back(
    session: AsyncSession, settings: Settings, used_up: dict[str, Any]
) -> None:
    respx.post(GROQ).mock(return_value=httpx.Response(429, headers={"retry-after": "900"}, json={}))
    respx.post(CLOUDFLARE).mock(return_value=httpx.Response(429, json={"errors": [used_up]}))

    with pytest.raises(NoModelAvailable) as busy:
        await question(session, settings)

    now = datetime.now(UTC)
    assert busy.value.configured
    assert busy.value.retry_at is not None
    # Groq says when, and Cloudflare's daily allowance starts again at midnight UTC.
    midnight = datetime.combine(now + timedelta(days=1), time(), UTC)
    soonest = min(now + timedelta(minutes=15), midnight)
    assert abs(busy.value.retry_at - soonest) < timedelta(minutes=1)
    cloudflare = (
        await session.scalars(select(ModelCall).where(ModelCall.provider == "cloudflare"))
    ).one()
    assert cloudflare.retry_at is not None
    assert (cloudflare.retry_at.astimezone(UTC).hour, cloudflare.retry_at.minute) == (0, 0)


@pytest.mark.db
@respx.mock
async def test_long_questions_skip_models_that_cannot_take_them(
    session: AsyncSession, settings: Settings
) -> None:
    respx.post(CLOUDFLARE).mock(return_value=model_reply(GOOD))

    answer = await question(session, settings, user="word " * 5_000)

    assert answer.model.provider == "cloudflare"
    assert await calls(session) == [("@cf/openai/gpt-oss-120b", "ok")]


@pytest.mark.db
@respx.mock
async def test_a_model_that_gives_short_answers_is_asked_for_short_ones(
    session: AsyncSession, settings: Settings
) -> None:
    busy = httpx.Response(429, headers={"retry-after": "120"}, json={})
    route = respx.post(GROQ).mock(side_effect=[busy, model_reply(GOOD)])
    respx.post(CLOUDFLARE).mock(return_value=model_reply(GOOD))

    assert (await question(session, settings)).model.name == "qwen/qwen3.8-27b"
    assert json.loads(route.calls.last.request.content)["max_completion_tokens"] == 1_000
    # That isn't enough for this one, so there's no use in asking.
    assert (await question(session, settings, min_output=1_500)).model.provider == "cloudflare"
    assert route.call_count == 2


@pytest.mark.db
@respx.mock
async def test_a_letter_comes_as_plain_text(session: AsyncSession, settings: Settings) -> None:
    empty = model_reply("<think>What to say?</think>\n")
    good = model_reply("Two lines.\n\nMore. ")
    busy = httpx.Response(429, headers={"retry-after": "1"}, json={})
    groq = respx.post(GROQ).mock(side_effect=[empty, good, empty])
    respx.post(CLOUDFLARE).mock(side_effect=[busy, good])

    async def letter(max_output: int) -> Answer[str]:
        return await ask_for_text(
            session, settings, "write_text",
            system="Write.", user="?", max_output=max_output, min_output=500,
        )  # fmt: skip

    answer = await letter(4_000)
    assert (answer.value, answer.model.label) == ("Two lines.\n\nMore.", "gpt-oss-120b on Groq")
    first, second = (json.loads(call.request.content) for call in groq.calls)
    assert "response_format" not in first and first["messages"][0]["content"] == "Write."
    assert (first["reasoning_effort"], first["max_completion_tokens"]) == ("none", 1_000)
    assert (second["reasoning_effort"], second["max_completion_tokens"]) == ("medium", 4_000)
    # There'd be no room for a thought like that, and for an answer after it.
    assert (await letter(2_900)).model.provider == "cloudflare"
    assert groq.call_count == 3


@pytest.mark.db
@respx.mock
async def test_the_best_model_is_worth_a_short_wait(
    session: AsyncSession, settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    waits: list[float] = []

    async def sleep(seconds: float) -> None:
        waits.append(seconds)

    monkeypatch.setattr("landswell.llm.router.asyncio.sleep", sleep)

    def busy(seconds: str) -> httpx.Response:
        return httpx.Response(429, headers={"retry-after": seconds}, json={})

    async def asks(*replies: httpx.Response) -> str:
        await session.execute(delete(ModelCall))
        waits.clear()
        respx.post(GROQ).mock(side_effect=replies)
        answer = await ask(
            session, settings, "fix_text", answer=Colour,
            system="Name a colour.", user="?", max_output=900, min_output=500, patience=5,
        )  # fmt: skip
        return answer.model.name

    good = model_reply(GOOD)
    assert await asks(busy("2"), good) == "openai/gpt-oss-120b"
    assert [round(wait) for wait in waits] == [2]
    # Not for that long, and not a second time.
    assert (await asks(busy("20"), good), waits) == ("qwen/qwen3.8-27b", [])
    assert (await asks(busy("2"), busy("2"), good), len(waits)) == ("qwen/qwen3.8-27b", 1)


@pytest.mark.db
async def test_without_keys_there_is_no_model(session: AsyncSession, settings: Settings) -> None:
    bare = settings.model_copy(update={"groq_api_key": None, "cloudflare_api_token": None})
    with pytest.raises(NoModelAvailable) as missing:
        await question(session, bare)
    assert not missing.value.configured


@pytest.mark.db
@respx.mock
async def test_pictures_go_to_models_that_can_see(
    session: AsyncSession, settings: Settings
) -> None:
    cloudflare = respx.post(CLOUDFLARE).respond(500)
    groq = respx.post(GROQ).mock(return_value=model_reply("Two boats"))
    picture = Picture("image/jpeg", b"boats")

    async def ask_about(count: int, purpose: Purpose = "read_picture") -> Answer[str]:
        return await ask_for_text(
            session, settings, purpose, system="What do you see?", user="Here", max_output=900,
            min_output=100, pictures=[picture] * count,
        )  # fmt: skip

    answer = await ask_about(3)
    assert (answer.value, answer.model.label) == ("Two boats", "qwen3.8-27b on Groq")
    [*shown, words] = json.loads(groq.calls.last.request.content)["messages"][1]["content"]
    one = {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64,Ym9hdHM="}}
    assert shown == [one] * 3
    assert words == {"type": "text", "text": "Here"}
    assert cloudflare.call_count == 1
    # Groq's takes three, and models that only read aren't asked at all.
    with pytest.raises(NoModelAvailable):
        await ask_about(4)
    with pytest.raises(NoModelAvailable):
        await ask_about(1, "read_cv")
    assert groq.call_count == 1
    assert "boats" not in repr(picture)


@pytest.mark.db
@respx.mock
async def test_the_log_never_holds_what_the_model_wrote(
    session: AsyncSession, settings: Settings
) -> None:
    refusal = {
        "error": {
            "code": "json_validate_failed",
            "message": "Failed to validate JSON.",
            "failed_generation": "Jude Okafor lives in Berlin",
        }
    }
    respx.post(GROQ).mock(side_effect=[httpx.Response(400, json=refusal), model_reply(GOOD)])

    await question(session, settings)

    errors = list(await session.scalars(select(ModelCall.error).order_by(ModelCall.id)))
    assert errors == ["400: json_validate_failed Failed to validate JSON.", None]


def test_blank_keys_count_as_missing() -> None:
    settings = Settings.model_validate({"groq_api_key": "  \n", "cloudflare_account_id": " a "})
    assert settings.groq_api_key is None
    assert settings.cloudflare_account_id == "a"
