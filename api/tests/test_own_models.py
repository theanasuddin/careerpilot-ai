"""Models that people pick themselves: choosing one, connecting an account, and who's asked then."""

import hashlib
import json
import uuid
from collections.abc import AsyncIterator, Iterator
from datetime import UTC, datetime, timedelta
from typing import Any, Literal

import httpx
import pytest
import respx
from fastapi import FastAPI
from pydantic import BaseModel, SecretStr
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from landswell.core.config import Settings
from landswell.db.models import ModelAccount, ModelCall, Preferences
from landswell.llm import own
from landswell.llm.catalog import Catalog
from landswell.llm.own import Chosen, routes_for
from landswell.llm.router import ROUTES, Answer, ask, ask_for_text, models_at_rest
from landswell.llm.trouble import Trouble, trouble_with
from landswell.tasks.errors import TaskError
from landswell.tasks.tick import HANDLERS, Context
from tests.agent_helpers import PIPELINES, set_up
from tests.conftest import TokenFactory, auth
from tests.cv_helpers import CLOUDFLARE, GROQ, model_reply
from tests.letter_helpers import Letters, code, draft, only_reads
from tests.openrouter_helpers import API, CHAT, KEY, PLACES, ROWS, SONNET, connected, place

pytestmark = [pytest.mark.db, pytest.mark.usefixtures("db")]

VERIFIER = "v" * 43


@pytest.fixture(autouse=True)
def outside() -> Iterator[None]:
    with respx.mock:
        lists_are(ROWS, PLACES)
        yield


def lists_are(models: list[dict[str, Any]], places: list[dict[str, Any]]) -> None:
    for path, rows in (("/models", models), ("/endpoints/zdr", places)):
        answer = httpx.Response(200, json={"data": rows})
        respx.get(f"{API}{path}").mock(return_value=answer)


@pytest.fixture(autouse=True)
def new_list(app: FastAPI, settings: Settings) -> None:
    app.state.catalog = Catalog(settings)


@pytest.fixture
def user_id() -> uuid.UUID:
    return uuid.uuid4()


@pytest.fixture
async def session(app: FastAPI) -> AsyncIterator[AsyncSession]:
    async with app.state.sessionmaker() as session:
        yield session


class Page:
    def __init__(self, client: httpx.AsyncClient, headers: dict[str, str]) -> None:
        self._client, self.headers = client, headers

    async def ask(self, method: str, path: str, **body: Any) -> httpx.Response:
        return await self._client.request(
            method, f"/models{path}", headers=self.headers, json=body or None
        )

    async def done(self, method: str, path: str, **body: Any) -> Any:
        response = await self.ask(method, path, **body)
        assert response.status_code == 200, response.text
        return response.json()

    async def pick(self, kind: str, name: str | None, own: bool = False) -> Any:
        return await self.done("PUT", f"/choices/{kind}", name=name, own=own)

    async def connect(self) -> Any:
        respx.post(f"{API}/auth/keys").mock(
            return_value=httpx.Response(200, json={"key": KEY, "user_id": "user_1"})
        )
        return await self.done("POST", "/account", code="from-their-page", verifier=VERIFIER)


@pytest.fixture
def page(client: httpx.AsyncClient, make_token: TokenFactory, user_id: uuid.UUID) -> Page:
    return Page(client, auth(make_token(user_id=user_id)))


def picks(now: Any) -> dict[str, str | None]:
    return {each["kind"]: each["picked"] and each["picked"]["title"] for each in now["work"]}


# Choosing


async def test_at_first_it_is_left_to_us(page: Page) -> None:
    now = await page.done("GET", "/choices")

    assert picks(now) == {"writing": None, "cv": None, "interview": None, "agent": None}
    [writing, cv, *_] = now["work"]
    assert writing["usual"] == [
        {"name": "qwen3.8-27b", "title": "Qwen 3.8 27B"},
        {"name": "gpt-oss-120b", "title": "gpt-oss-120b"},
    ]
    assert [each["title"] for each in cv["usual"]] == ["gpt-oss-120b", "Qwen 3.8 27B"]
    assert now["account"] is None and now["connect_at"] == "https://openrouter.ai/auth"


async def test_one_of_the_shared_ones(
    page: Page, session: AsyncSession, settings: Settings, user_id: uuid.UUID
) -> None:
    now = await page.pick("writing", "gpt-oss-120b")
    assert picks(now)["writing"] == "gpt-oss-120b"
    now = await page.pick("agent", "qwen3.8-27b")
    assert picks(now) | {"cv": None} == {
        "writing": "gpt-oss-120b", "cv": None, "interview": None, "agent": "Qwen 3.8 27B",
    }  # fmt: skip

    routes = await routes_for(session, settings, user_id, "writing")
    names = [model.label for model in routes["write_text"]]
    # Its copies come first, in their usual order, and the others stay behind them.
    assert names == [
        "gpt-oss-120b on Groq", "gpt-oss-120b on Cloudflare",
        "qwen3.8-27b on Groq", "qwen3.8-27b on Cloudflare",
    ]  # fmt: skip
    assert await routes_for(session, settings, user_id, "cv") is ROUTES
    assert await routes_for(session, settings, None, "writing") is ROUTES

    assert picks(await page.pick("writing", None))["writing"] is None


async def test_what_cannot_be_picked(page: Page) -> None:
    assert code(await page.ask("PUT", "/choices/writing", name="gemma-4-26b-a4b-it")) == (
        404, "not_found",
    )  # fmt: skip
    # That one takes an account.
    assert code(await page.ask("PUT", "/choices/writing", name=SONNET.name, own=True)) == (
        409, "not_connected",
    )  # fmt: skip
    await page.connect()
    assert code(await page.ask("PUT", "/choices/writing", name="nobody/knows-it", own=True)) == (
        404, "not_found",
    )  # fmt: skip
    assert (await page.ask("PUT", "/choices/poems", name=None)).status_code == 422


async def test_a_choice_changes_no_score(
    page: Page, session: AsyncSession, user_id: uuid.UUID
) -> None:
    await page.pick("cv", None)
    when = select(Preferences.updated_at).where(Preferences.user_id == user_id)
    before = await session.scalar(when)
    await session.commit()
    await page.pick("cv", "qwen3.8-27b")
    assert before and await session.scalar(when) == before


async def test_the_list_to_pick_from(page: Page) -> None:
    offer = await page.done("GET", "/offered")

    first, second, third = offer["models"]
    assert (first["title"], first["maker"], first["strength"]) == (
        "Claude Sonnet 5.6", "Anthropic", 59,
    )  # fmt: skip
    assert first["costs"] == {
        "writing": 0.042, "cv": 0.037, "interview": 0.009, "agent": 0.08,
    }  # fmt: skip
    assert offer["strongest"] == first["name"]
    assert offer["best_for_its_price"] == second["name"]
    assert offer["best_free"] == third["name"]
    assert third["free"] and third["costs"]["agent"] == 0
    assert offer["strict"]


async def test_when_they_do_not_say_who_holds_on_to_questions(
    page: Page, app: FastAPI, session: AsyncSession, user_id: uuid.UUID
) -> None:
    lists_are(ROWS, [])

    offer = await page.done("GET", "/offered")
    assert len(offer["models"]) == 3 and not offer["strict"]

    await page.connect()
    await page.pick("writing", SONNET.name, own=True)
    assert (await own.read_chosen(session, user_id))["writing"].only == ()


async def test_without_a_list(page: Page) -> None:
    respx.get(f"{API}/models").mock(return_value=httpx.Response(503))
    assert code(await page.ask("GET", "/offered")) == (503, "openrouter_down")


# The account


async def test_connecting_an_account(
    page: Page, app: FastAPI, session: AsyncSession, user_id: uuid.UUID
) -> None:
    now = await page.connect()

    [exchange] = [call.request for call in respx.calls if call.request.url.path.endswith("/keys")]
    assert json.loads(exchange.content) == {
        "code": "from-their-page", "code_verifier": VERIFIER, "code_challenge_method": "S256",
    }  # fmt: skip
    # The key's page at OpenRouter goes by its fingerprint. The key itself never leaves us.
    name = hashlib.sha256(KEY.encode()).hexdigest()
    assert now["account"]["page"] == f"https://openrouter.ai/keys/{name}"
    assert now["account"]["trouble"] is None and KEY not in json.dumps(now)
    kept = await session.get_one(ModelAccount, user_id)
    assert KEY.encode() not in kept.sealed_key
    key = own.key_of(app.state.settings, kept)
    assert key and key.get_secret_value() == KEY

    now = await page.pick("writing", SONNET.name, own=True)
    assert picks(now)["writing"] == "Claude Sonnet 5.6"
    assert (await own.read_chosen(session, user_id))["writing"] == SONNET


async def test_the_export_leaves_the_key_out(page: Page, client: httpx.AsyncClient) -> None:
    await page.connect()
    everything = (await client.get("/me/export", headers=page.headers)).json()
    [account] = everything["model_accounts"]
    assert set(account) == {"connected_at"}


@pytest.mark.parametrize(
    ("answer", "expected"),
    [
        (httpx.Response(403, json={"error": {"message": "Invalid code"}}), (409, "not_accepted")),
        (httpx.Response(500), (503, "openrouter_down")),
        (httpx.Response(200, json={"user_id": "user_1"}), (503, "openrouter_down")),
        (httpx.ReadTimeout("Too slow"), (503, "openrouter_down")),
    ],
)
async def test_an_account_that_does_not_connect(
    page: Page, answer: httpx.Response | Exception, expected: tuple[int, str]
) -> None:
    respx.post(f"{API}/auth/keys").mock(side_effect=[answer])
    response = await page.ask("POST", "/account", code="old", verifier=VERIFIER)
    assert code(response) == expected
    assert (await page.done("GET", "/choices"))["account"] is None


async def test_disconnecting_it(page: Page, session: AsyncSession, user_id: uuid.UUID) -> None:
    await page.connect()
    await page.pick("writing", SONNET.name, own=True)
    await page.pick("cv", "qwen3.8-27b")

    now = await page.done("DELETE", "/account")

    # What didn't go through the account stays as they picked it.
    assert now["account"] is None
    assert (picks(now)["writing"], picks(now)["cv"]) == (None, "Qwen 3.8 27B")
    assert await session.get(ModelAccount, user_id) is None
    assert code(await page.ask("GET", "/account")) == (404, "not_found")


async def test_what_the_account_was_used_for(page: Page) -> None:
    await page.connect()
    about = {
        "label": "Landswell", "usage_monthly": 0.4213, "limit_remaining": 4.5,
        "free_model_daily_requests": {"used": 3, "limit": 50, "remaining": 47},
    }  # fmt: skip
    route = respx.get(f"{API}/key").mock(return_value=httpx.Response(200, json={"data": about}))

    assert await page.done("GET", "/account") == {
        "used_this_month": 0.4213, "left": 4.5, "free_left": 47, "free_a_day": 50,
    }  # fmt: skip

    assert route.calls.last.request.headers["authorization"] == f"Bearer {KEY}"
    route.mock(return_value=httpx.Response(401, json={"error": {"message": "User not found"}}))
    assert code(await page.ask("GET", "/account")) == (409, "not_accepted")
    route.mock(return_value=httpx.Response(200, json={"data": None}))
    assert code(await page.ask("GET", "/account")) == (503, "openrouter_down")


async def test_a_key_that_no_longer_opens(
    page: Page, session: AsyncSession, settings: Settings, user_id: uuid.UUID
) -> None:
    before = settings.model_copy(update={"groq_api_key": SecretStr("the one before")})
    await connected(session, before, user_id, "writing")

    account = (await page.done("GET", "/choices"))["account"]

    assert account["trouble"] == "disconnected" and "Connect it again" in account["said"]
    assert await routes_for(session, settings, user_id, "writing") is ROUTES


# The list changes


async def look_again(app: FastAPI, session: AsyncSession, settings: Settings) -> object:
    """What the scheduler does once a day."""
    async with httpx.AsyncClient() as client:
        context = Context(session, app.state.sessionmaker, client, settings, 1)
        return await HANDLERS[own.KEEP_UP](context, {})


async def test_choices_keep_up_with_the_list(
    app: FastAPI, page: Page, session: AsyncSession, settings: Settings, user_id: uuid.UUID
) -> None:
    await connected(session, settings, user_id, "writing", "agent")
    await own.choose(session, user_id, "cv", Chosen(name="qwen3.8-27b", title="Qwen 3.8 27B"))
    assert await look_again(app, session, settings) == 0

    # Amazon begins to hold on to questions, and another company runs it without doing so.
    now = [*PLACES[2:], place(SONNET.name, "amazon-bedrock", True), place(SONNET.name, "azure")]
    lists_are(ROWS, now)
    assert await look_again(app, session, settings) == 1
    chosen = await own.read_chosen(session, user_id)
    assert (chosen["writing"].only, chosen["agent"].only) == (("azure",), ("azure",))
    assert not chosen["cv"].own and chosen["cv"].title == "Qwen 3.8 27B"

    # They no longer say, so it stays with the one that didn't.
    lists_are(ROWS, [])
    assert await look_again(app, session, settings) == 0


async def test_one_that_nobody_offers_any_more_is_not_asked(
    app: FastAPI, page: Page, session: AsyncSession, settings: Settings, user_id: uuid.UUID
) -> None:
    await connected(session, settings, user_id, "writing")
    lists_are(ROWS, [*PLACES[2:], place(SONNET.name, "anthropic", True)])
    assert await look_again(app, session, settings) == 1

    assert await routes_for(session, settings, user_id, "writing") is ROUTES
    now = await page.done("GET", "/choices")
    # It's still what they picked, and they hear why it does nothing.
    assert picks(now)["writing"] == "Claude Sonnet 5.6"
    assert (now["account"]["trouble"], now["account"]["said"]) == (
        "nobody",
        "Claude Sonnet 5.6 didn't answer: "
        "at the moment nobody offers it at OpenRouter without keeping what it reads.",
    )

    lists_are(ROWS, PLACES)
    assert await look_again(app, session, settings) == 1
    assert (await page.done("GET", "/choices"))["account"]["trouble"] is None
    routes = await routes_for(session, settings, user_id, "writing")
    assert routes["write_text"][0].is_own


async def test_the_list_is_looked_at_once_a_day(
    app: FastAPI, session: AsyncSession, settings: Settings, user_id: uuid.UUID
) -> None:
    morning = datetime(2026, 12, 26, 6, 0, tzinfo=UTC)
    # There's no need for it while nobody has an account.
    assert not await own.queue_keeping_up(session, morning)
    await connected(session, settings, user_id)
    assert await own.queue_keeping_up(session, morning)
    assert not await own.queue_keeping_up(session, morning + timedelta(hours=12))
    assert await own.queue_keeping_up(session, morning + timedelta(days=1))

    respx.get(f"{API}/models").mock(return_value=httpx.Response(503))
    with pytest.raises(TaskError, match="No list of models"):
        await look_again(app, session, settings)


# Asking


class Colour(BaseModel):
    name: Literal["red", "blue"]


type Asked = Answer[Any]


async def for_text(session: AsyncSession, settings: Settings, user_id: uuid.UUID) -> Asked:
    routes = await routes_for(session, settings, user_id, "writing")
    return await ask_for_text(
        session, settings, "write_text", models=routes["write_text"], system="Write.",
        user="Mira", max_output=1_000, min_output=500, temperature=0.6, user_id=user_id,
    )  # fmt: skip


async def for_json(session: AsyncSession, settings: Settings, user_id: uuid.UUID) -> Asked:
    routes = await routes_for(session, settings, user_id, "writing")
    return await ask(
        session, settings, "fix_text", models=routes["fix_text"], system="Name a colour.",
        user="Mira", answer=Colour, max_output=1_000, min_output=500, user_id=user_id,
    )  # fmt: skip


async def test_theirs_is_asked_first(
    session: AsyncSession, settings: Settings, user_id: uuid.UUID
) -> None:
    await connected(session, settings, user_id, "writing")
    route = respx.post(CHAT).mock(return_value=model_reply("A letter."))

    answer = await for_text(session, settings, user_id)

    assert (answer.value, answer.model.label, answer.instead) == (
        "A letter.", "claude-sonnet-5.6 on OpenRouter", None,
    )  # fmt: skip
    request = route.calls.last.request
    assert request.headers["authorization"] == f"Bearer {KEY}"
    assert json.loads(request.content) == {
        "model": "anthropic/claude-sonnet-5.6",
        "messages": [
            {"role": "system", "content": "Write."}, {"role": "user", "content": "Mira"},
        ],
        # Nobody may keep it, not even to look for misuse. And it takes no temperature.
        "provider": {"zdr": True, "data_collection": "deny", "only": ["amazon-bedrock"]},
        "reasoning": {"effort": "low"},
        # Room to think, on top of what the answer takes.
        "max_tokens": 5_000,
    }  # fmt: skip
    [call] = await session.scalars(select(ModelCall))
    assert (call.provider, call.status, call.user_id) == ("openrouter", "ok", user_id)
    # Only this person's key opens it, so it's in nothing that we'd print.
    assert KEY not in repr(answer)


async def test_one_that_never_thinks(
    session: AsyncSession, settings: Settings, user_id: uuid.UUID
) -> None:
    quiet = SONNET.model_copy(update={"effort": None, "warm": True})
    await connected(session, settings, user_id, "writing", picked=quiet)
    route = respx.post(CHAT).mock(return_value=model_reply("A letter."))
    await for_text(session, settings, user_id)
    body = json.loads(route.calls.last.request.content)
    assert (body["temperature"], body["max_tokens"], "reasoning" in body) == (0.6, 1_000, False)

    silent = SONNET.model_copy(update={"effort": "none"})
    await own.choose(session, user_id, "writing", silent)
    await for_text(session, settings, user_id)
    body = json.loads(route.calls.last.request.content)
    assert (body["reasoning"], body["max_tokens"]) == ({"enabled": False}, 1_000)


async def test_an_answer_in_json(
    session: AsyncSession, settings: Settings, user_id: uuid.UUID
) -> None:
    await connected(session, settings, user_id, "writing")
    route = respx.post(CHAT).mock(
        side_effect=[
            model_reply({"name": "red"}),
            # Of those that have the model, nobody keeps to schemas. The next one tries hard.
            httpx.Response(404, json={"error": {"code": 404, "message": "No endpoints found"}}),
            model_reply('Here you go: {"name": "blue"}'),
        ]
    )

    first = await for_json(session, settings, user_id)
    second = await for_json(session, settings, user_id)

    assert (first.value.name, second.value.name, second.instead) == ("red", "blue", None)
    strict, _, loose = (json.loads(call.request.content) for call in route.calls)
    assert strict["response_format"]["json_schema"]["strict"] is True
    keeps_nothing = {"zdr": True, "data_collection": "deny", "only": ["amazon-bedrock"]}
    assert strict["provider"] == keeps_nothing | {"require_parameters": True}
    assert '"additionalProperties":false' in strict["messages"][0]["content"]
    assert "response_format" not in loose
    assert loose["provider"] == keeps_nothing


def error(status: int, message: str, **headers: str) -> httpx.Response:
    said = {"error": {"code": status, "message": message}}
    return httpx.Response(status, json=said, headers=headers)


@pytest.mark.parametrize(
    ("reply", "why"),
    [
        (error(402, "Insufficient credits. Add more"), "there's no credit left in your"),
        (error(402, "Key limit exceeded"), "the limit you've set for Landswell"),
        (error(403, "Key limit exceeded (monthly limit)"), "the limit you've set for Landswell"),
        (error(401, "User not found."), "so connect your account again"),
        (error(404, "No endpoints found matching your data policy"), "nobody offers it"),
        (error(403, "Your input was flagged"), "a safety check at OpenRouter"),
        (error(429, "Rate limit exceeded: free-models-per-day"), "too many questions right now"),
        (error(502, "Provider returned error"), "something went wrong at OpenRouter"),
        (httpx.ReadTimeout("Too slow"), "it took too long"),
        # It had begun, so it was a 200.
        (
            httpx.Response(200, json={"error": {"code": 402, "message": "Out of credits"}}),
            "there's no credit left in your",
        ),
        (model_reply("Half a", finish_reason="error"), "something went wrong at OpenRouter"),
    ],
)
async def test_a_free_one_takes_over_and_says_why(
    session: AsyncSession,
    settings: Settings,
    user_id: uuid.UUID,
    reply: httpx.Response | Exception,
    why: str,
) -> None:
    await connected(session, settings, user_id, "writing")
    respx.post(CHAT).mock(side_effect=[reply])
    respx.post(GROQ).mock(return_value=model_reply("A letter."))

    answer = await for_text(session, settings, user_id)

    assert answer.model.label == "qwen3.8-27b on Groq"
    assert answer.instead and answer.instead.startswith("Claude Sonnet 5.6 didn't answer: ")
    assert why in answer.instead


async def test_it_rests_for_the_person_whose_account_it_is(
    session: AsyncSession, settings: Settings, user_id: uuid.UUID
) -> None:
    await connected(session, settings, user_id, "writing")
    in_an_hour = str(round((datetime.now(UTC) + timedelta(hours=1)).timestamp() * 1000))
    route = respx.post(CHAT).mock(
        side_effect=[error(429, "Slow down", **{"x-ratelimit-reset": in_an_hour})]
    )
    respx.post(GROQ).mock(return_value=model_reply("A letter."))

    first = await for_text(session, settings, user_id)
    second = await for_text(session, settings, user_id)

    # The second time nobody bothers it, and it's still said.
    assert route.call_count == 1 and second.instead == first.instead
    until = (await models_at_rest(session, user_id))["openrouter", SONNET.name]
    assert 59 <= (until - datetime.now(UTC)).total_seconds() / 60 <= 60
    assert await models_at_rest(session, uuid.uuid4()) == {} == await models_at_rest(session)


async def test_no_credit_is_no_reason_to_rest(
    session: AsyncSession, settings: Settings, user_id: uuid.UUID
) -> None:
    await connected(session, settings, user_id, "writing")
    respx.post(CHAT).mock(side_effect=[error(402, "Insufficient credits"), model_reply("Theirs.")])
    respx.post(GROQ).mock(return_value=model_reply("Ours."))

    first = await for_text(session, settings, user_id)
    # They've added some in the meantime.
    second = await for_text(session, settings, user_id)

    assert (first.value, second.value, second.instead) == ("Ours.", "Theirs.", None)


async def test_the_page_says_what_is_wrong(
    page: Page, session: AsyncSession, settings: Settings, user_id: uuid.UUID
) -> None:
    await connected(session, settings, user_id, "writing")
    respx.post(CHAT).mock(side_effect=[error(402, "Insufficient credits"), model_reply("Fine.")])
    respx.post(GROQ).mock(return_value=model_reply("Ours."))

    await for_text(session, settings, user_id)
    account = (await page.done("GET", "/choices"))["account"]
    assert account["trouble"] == "no_credit"
    assert account["said"] == (
        "Claude Sonnet 5.6 didn't answer: there's no credit left in your OpenRouter account."
    )

    await for_text(session, settings, user_id)
    assert (await page.done("GET", "/choices"))["account"]["trouble"] is None

    # What went wrong before they connected it again is over.
    await session.execute(update(ModelCall).values(status="refused", error="401: User not found."))
    await session.commit()
    assert (await page.done("GET", "/choices"))["account"]["trouble"] == "disconnected"
    assert (await page.connect())["account"]["trouble"] is None


@pytest.mark.parametrize(
    ("status", "said", "trouble"),
    [
        ("refused", "402: 402 Insufficient credits", "no_credit"),
        ("bad_answer", "The answer was cut off", "failed"),
        ("bad_answer", "400: 400 Bad request", "failed"),
        ("timeout", "No answer in time", "slow"),
        ("unavailable", None, "failed"),
    ],
)
def test_what_a_failure_means(status: str, said: str | None, trouble: Trouble) -> None:
    assert trouble_with(status, said) == trouble


# In a letter


@pytest.fixture
async def letters(
    app: FastAPI, client: httpx.AsyncClient, page: Page, user_id: uuid.UUID
) -> Letters:
    ids = await set_up(app, user_id, PIPELINES)
    letters = Letters(client, page.headers)
    letters.application = (await letters.done("PUT", f"/jobs/{ids[PIPELINES]}/saved"))["id"]
    return letters


GOOD_DRAFT = draft(
    [
        "At Some Company I built pipelines in Python and Spark.",
        "Before that I wrote dbt models, and I liked how much you could tell from them.",
    ],
    [
        "You ask for Python, SQL, Spark and Airflow, and those are the tools I work with.",
        "I could walk you through one of the pipelines, from the first line of code to the last.",
    ],
)


def of_the_draft(letter: Any) -> tuple[str, str | None]:
    [step] = [step for step in letter["steps"] if step["kind"] == "draft"]
    return step["made_by"], step["found"]


async def test_a_letter_by_the_model_they_picked(
    letters: Letters, session: AsyncSession, settings: Settings, user_id: uuid.UUID
) -> None:
    await connected(session, settings, user_id, "writing")
    respx.post(CLOUDFLARE).mock(side_effect=only_reads())
    respx.post(GROQ).mock(return_value=GOOD_DRAFT)
    respx.post(CHAT).mock(side_effect=[GOOD_DRAFT, error(402, "Insufficient credits"), GOOD_DRAFT])

    letter = await letters.write()
    assert letter["made_by"] == "claude-sonnet-5.6 on OpenRouter"
    assert of_the_draft(letter) == ("claude-sonnet-5.6 on OpenRouter", "60 words")

    letter = await letters.write()
    assert of_the_draft(letter) == (
        "qwen3.8-27b on Groq",
        "60 words. Claude Sonnet 5.6 didn't answer: there's no credit left in your OpenRouter "
        "account.",
    )
    # The one they picked could write it now.
    assert (await letters.texts())["better_writer"]
    await own.choose(session, user_id, "writing", None)
    assert not (await letters.texts())["better_writer"]
