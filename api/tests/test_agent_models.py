"""The agent's model: which one gets a question, and what happens when it can't answer."""

import uuid
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx2
import pytest
from agents import ModelResponse, ModelSettings, ModelTracing
from fastapi import FastAPI
from sqlalchemy import select

from careerpilot.agent.deadline import Deadline
from careerpilot.agent.models import ANSWER_NOW, RoutedModel
from careerpilot.agent.steps import ModelAnswer
from careerpilot.agent.tools import TOOLS
from careerpilot.core.config import Settings
from careerpilot.db.models import ModelCall
from careerpilot.llm.router import NoModelAvailable
from tests.agent_helpers import CLOUDFLARE, GPT, QWEN, Reply, World, chat, refused
from tests.matching_helpers import add_empty_person

pytestmark = [pytest.mark.db, pytest.mark.usefixtures("db")]

QUESTION: list[Any] = [{"role": "user", "content": "Find backend jobs"}]
AFTER_A_CALL: list[Any] = [
    *QUESTION,
    {"type": "function_call", "call_id": "c1", "id": "c1", "name": "search_jobs",
     "arguments": '{"why": "Look"}'},
    {"type": "function_call_output", "call_id": "c1", "output": "No open jobs match."},
]  # fmt: skip


type MakeModel = Callable[..., RoutedModel]


@pytest.fixture
def make(app: FastAPI, settings: Settings) -> MakeModel:
    def model(world: World, seconds: float = 120, **values: Any) -> RoutedModel:
        async def not_really(_: float) -> None:
            return None

        return RoutedModel(
            app.state.sessionmaker, values.pop("settings", settings),
            user_id=values.pop("user_id", None), deadline=Deadline(seconds),
            wait=values.pop("wait", not_really),
            http_client=httpx2.AsyncClient(transport=httpx2.MockTransport(world)), **values,
        )  # fmt: skip

    return model


async def ask(model: RoutedModel, question: Any = QUESTION, system: str = "Help") -> ModelResponse:
    return await model.get_response(
        system, question, ModelSettings(), list(TOOLS), None, [], ModelTracing.DISABLED
    )


@pytest.fixture
def log(app: FastAPI) -> Callable[[], Awaitable[list[ModelCall]]]:
    async def read() -> list[ModelCall]:
        async with app.state.sessionmaker() as session:
            return list(await session.scalars(select(ModelCall).order_by(ModelCall.id)))

    return read


async def test_the_first_model_answers(app: FastAPI, make: MakeModel, log: Any) -> None:
    world = World(gpt=[chat(tool="search_jobs", tokens=(1_400, 1_024, 60))])
    heard: list[ModelAnswer] = []
    user_id = uuid.uuid4()
    async with app.state.sessionmaker() as session:
        await add_empty_person(session, user_id)

    response = await ask(make(world, on_answer=heard.append, user_id=user_id))

    [body] = world.asked
    assert (body["model"], body["temperature"], body["parallel_tool_calls"]) == (GPT, 0, False)
    assert (body["reasoning_effort"], body["max_completion_tokens"]) == ("low", 1_800)
    assert len(body["tools"]) == len(TOOLS) and "tool_choice" not in body
    assert body["messages"][0] == {"role": "system", "content": "Help"}
    assert response.usage.input_tokens == 1_400
    [answer] = heard
    assert answer.model == "gpt-oss-120b on Groq"
    assert (answer.input_tokens, answer.cached_tokens, answer.output_tokens) == (1_400, 1_024, 60)
    [row] = await log()
    assert (row.purpose, row.provider, row.model, row.status) == ("run_agent", "groq", GPT, "ok")
    assert (row.user_id, row.input_tokens, row.output_tokens) == (user_id, 1_400, 60)


async def test_a_busy_model_rests_until_it_said(make: MakeModel, log: Any) -> None:
    world = World(gpt=[refused(429, "Slow down", retry_after="40")], qwen=[chat()])
    model = make(world)

    await ask(model)
    await ask(model)

    # The second question doesn't bother the first model.
    assert world.models == [GPT, QWEN, QWEN]
    # Qwen writes at most 1,000 tokens a minute on the free plan.
    assert world.asked[1]["max_completion_tokens"] == 1_000
    busy = (await log())[0]
    assert busy.status == "rate_limited"
    assert 30 < (busy.retry_at - datetime.now(UTC)).total_seconds() <= 40


async def test_cloudflare_goes_on_where_groq_stopped(make: MakeModel) -> None:
    world = World(gpt=[refused(429, "Slow down")], qwen=[refused(503, "Down")], cloudflare=[chat()])

    await ask(make(world), AFTER_A_CALL)

    assert world.models == [GPT, QWEN, CLOUDFLARE]
    body = world.asked[-1]
    assert body["max_tokens"] == 1_800 and "max_completion_tokens" not in body
    # It refuses a message whose content is null.
    called = body["messages"][2]
    assert called["content"] == "" and called["tool_calls"][0]["function"]["name"] == "search_jobs"
    assert world.asked[0]["messages"][2]["content"] is None


@pytest.mark.parametrize(
    ("reply", "status"),
    [
        (refused(413, "Request too large"), "too_large"),
        # Groq says 429 to a question that would never fit.
        (refused(429, "Request too large for model", retry_after="5"), "too_large"),
        (refused(400, "Failed to call a function"), "bad_answer"),
        (chat("They want", tokens=(900, 0, 1_800)), "bad_answer"),
        (chat(tool="send_email"), "bad_answer"),
        (chat(tool="search_jobs", sent="{why: Look"), "bad_answer"),
        (chat(tool="search_jobs", sent='["Look"]'), "bad_answer"),
        (chat(""), "bad_answer"),
        (httpx2.ReadTimeout("Too slow"), "timeout"),
        (httpx2.ConnectError("No route"), "unavailable"),
    ],
)
async def test_the_next_model_gets_what_the_first_could_not_answer(
    make: MakeModel, log: Any, reply: Reply, status: str
) -> None:
    world = World(gpt=[reply], qwen=[chat()])
    heard: list[ModelAnswer] = []

    await ask(make(world, on_answer=heard.append))

    assert world.models == [GPT, QWEN]
    assert [row.status for row in await log()] == [status, "ok"]
    # Only the answer that counts goes on the step.
    assert [answer.model for answer in heard] == ["qwen3.8-27b on Groq"]


async def test_a_long_question_goes_to_the_model_with_room(make: MakeModel) -> None:
    world = World(gpt=[chat()], qwen=[chat()], cloudflare=[chat()])
    await ask(make(world), system="A long profile. " * 1_800)
    assert world.models == [CLOUDFLARE]


async def test_waiting_a_moment_for_a_free_model(make: MakeModel) -> None:
    waits: list[float] = []

    async def wait(seconds: float) -> None:
        waits.append(seconds)
        async with sessions() as session:
            # As if the time had passed.
            for row in await session.scalars(select(ModelCall)):
                row.retry_at = datetime.now(UTC) - timedelta(seconds=1)
            await session.commit()

    world = World(
        gpt=[refused(429, "Slow down", retry_after="12"), chat()],
        qwen=[refused(429, "Slow down", retry_after="25")],
        cloudflare=[refused(500, "Down")],
    )
    model = make(world, wait=wait)
    sessions = model._sessions

    await ask(model)

    # Until the first of them is back.
    assert len(waits) == 1 and 10 < waits[0] < 13
    assert world.models == [GPT, QWEN, CLOUDFLARE, GPT]


@pytest.mark.parametrize(("rest", "left"), [("90", 120.0), ("20", 5.0)])
async def test_when_the_wait_would_be_too_long(make: MakeModel, rest: str, left: float) -> None:
    busy = refused(429, "Slow down", retry_after=rest)
    world = World(gpt=[busy], qwen=[busy], cloudflare=[busy])

    with pytest.raises(NoModelAvailable) as caught:
        await ask(make(world, seconds=left))

    assert caught.value.configured and caught.value.retry_at is not None
    assert world.models == [GPT, QWEN, CLOUDFLARE]


async def test_the_last_question_gets_no_tools(make: MakeModel) -> None:
    async def last() -> bool:
        return True

    world = World(gpt=[chat(tool="search_jobs")], qwen=[chat("Two of them fit.")])
    await ask(make(world, before=last), AFTER_A_CALL)

    body = world.asked[0]
    # The tools stay, so what the provider remembers of the question still fits.
    assert body["tool_choice"] == "none" and body["tools"]
    assert body["messages"][-1] == {"role": "user", "content": ANSWER_NOW}
    # A model that calls one anyway hasn't answered.
    assert world.models == [GPT, QWEN]


async def test_without_any_keys(make: MakeModel) -> None:
    world = World()
    nothing = Settings(environment="test", supabase_url="https://test-project.supabase.co")
    with pytest.raises(NoModelAvailable) as caught:
        await ask(make(world, settings=nothing))
    assert not caught.value.configured and not world.asked
