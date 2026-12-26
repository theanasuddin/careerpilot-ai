"""How much one address and one person get, by the minute and by the day."""

import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
import pytest
from fastapi import Request

from landswell.api import me as route
from landswell.core import limits
from landswell.core.auth import TokenVerifier, get_token_verifier
from landswell.core.config import Settings
from landswell.core.headers import HEADERS
from landswell.core.limits import Limiter, address_of
from landswell.db.usage import DAILY_LIMITS, SHARES, use_one
from landswell.main import create_app
from tests.conftest import TokenFactory, auth


class Clock:
    now = 100.0

    def __call__(self) -> float:
        return self.now


def test_so_many_times_in_so_many_seconds() -> None:
    clock = Clock()
    limiter = Limiter(2, 60, clock)
    assert limiter.wait_for("one") == 0
    clock.now += 10
    assert limiter.wait_for("one") == 0
    clock.now += 20
    # The first of them counts for another half minute.
    assert limiter.wait_for("one") == 30
    assert limiter.wait_for("other") == 0
    clock.now += 30
    assert limiter.wait_for("one") == 0
    # One that was refused didn't count.
    assert limiter.wait_for("one") == 10


def test_it_forgets_the_ones_that_went_quiet(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(limits, "MOST_KNOWN", 2)
    limiter = Limiter(1, 60, Clock())
    for who in ("one", "two", "three"):
        assert limiter.wait_for(who) == 0
    assert limiter.wait_for("three") and not limiter.wait_for("one")


@pytest.mark.parametrize(
    ("said", "address"),
    [
        ("203.0.113.7", "203.0.113.7"),
        # Two devices in one home.
        ("2001:db8:1:2:aaaa::1", "2001:db8:1:2::/64"),
        ("2001:db8:1:2:bbbb::9", "2001:db8:1:2::/64"),
        ("2001:db8:1:3::1", "2001:db8:1:3::/64"),
        ("testclient", "testclient"),
    ],
)
def test_who_shares_an_address(said: str, address: str) -> None:
    request = Request({"type": "http", "headers": [(b"x-real-ip", said.encode())]})
    assert address_of(request) == address


@asynccontextmanager
async def with_limits(
    settings: Settings, verifier: TokenVerifier, **changes: Any
) -> AsyncIterator[httpx.AsyncClient]:
    app = create_app(settings.model_copy(update=changes))
    app.dependency_overrides[get_token_verifier] = lambda: verifier
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as http:
        yield http


async def test_an_address_that_asks_too_much(settings: Settings, verifier: TokenVerifier) -> None:
    async with with_limits(settings, verifier, requests_per_address=2) as http:
        home = {"x-real-ip": "203.0.113.7", "Origin": "http://localhost:3000"}
        for _ in range(2):
            assert (await http.get("/health", headers=home)).status_code == 200
        refused = await http.get("/health", headers=home)
        assert refused.status_code == 429
        assert refused.json()["error"]["code"] == "too_many"
        assert 0 < int(refused.headers["retry-after"]) <= 60
        # The web app can read why, and it has the same headers as any other answer.
        assert refused.headers["access-control-allow-origin"] == "http://localhost:3000"
        assert refused.headers["x-frame-options"] == "DENY"
        elsewhere = await http.get("/health", headers={"x-real-ip": "203.0.113.8"})
        assert elsewhere.status_code == 200


async def test_every_answer_has_the_headers(client: httpx.AsyncClient) -> None:
    for path in ("/health", "/nowhere", "/me"):
        answer = await client.get(path)
        assert {name: answer.headers[name] for name in HEADERS} == HEADERS


async def test_the_docs_are_only_for_whoever_works_on_it(
    settings: Settings, verifier: TokenVerifier
) -> None:
    for environment, status in (("local", 200), ("production", 404)):
        async with with_limits(settings, verifier, environment=environment) as http:
            for path in ("/docs", "/openapi.json"):
                assert (await http.get(path)).status_code == status, (environment, path)


@pytest.mark.db
@pytest.mark.usefixtures("db")
async def test_a_person_who_asks_too_much(
    settings: Settings, verifier: TokenVerifier, make_token: TokenFactory
) -> None:
    async with with_limits(settings, verifier, requests_per_person=2) as http:
        one, other = auth(make_token()), auth(make_token())
        assert [(await http.get("/me", headers=one)).status_code for _ in range(3)] == [
            200,
            200,
            429,
        ]
        # Even from the same address.
        assert (await http.get("/me", headers=other)).status_code == 200


@pytest.mark.db
@pytest.mark.usefixtures("db")
async def test_whats_left_of_today(client: httpx.AsyncClient, make_token: TokenFactory) -> None:
    user_id = uuid.uuid4()
    headers = auth(make_token(user_id))
    await client.get("/me", headers=headers)

    async def left() -> dict[str, tuple[int, int]]:
        answer = (await client.get("/me/shares", headers=headers)).json()
        renews_at = datetime.fromisoformat(answer["renews_at"])
        assert timedelta() < renews_at - datetime.now(UTC) <= timedelta(days=1)
        return {share["what"]: (share["left"], share["a_day"]) for share in answer["shares"]}

    fresh = await left()
    # Nobody plans their day by the others.
    others = {
        *("change_in_demo", "watch_letter"),
        *("send_message", "set_document", "add_attachment"),
    }
    assert set(fresh) == set(SHARES) == set(DAILY_LIMITS) - others
    assert all(left == a_day for left, a_day in fresh.values())

    sessions = client._transport.app.state.sessionmaker  # type: ignore[attr-defined]
    async with sessions() as session:
        for _ in range(4):
            await use_one(session, user_id, "try_email")
        await use_one(session, user_id, "run_agent")
        await session.commit()
    assert await left() == fresh | {"try_email": (0, 3), "run_agent": (9, 10)}


@pytest.mark.db
@pytest.mark.usefixtures("db")
async def test_the_export_isnt_for_every_minute(
    client: httpx.AsyncClient, make_token: TokenFactory, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(route, "_exports", Limiter(1, 60))
    headers = auth(make_token())
    assert (await client.get("/me/export", headers=headers)).status_code == 200
    refused = await client.get("/me/export", headers=headers)
    assert refused.status_code == 429 and "Try again" in refused.json()["error"]["message"]
    assert (await client.get("/me/export", headers=auth(make_token()))).status_code == 200
