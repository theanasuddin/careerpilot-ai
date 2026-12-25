"""The settings for emails, one to try, and the page behind the link that stops them."""

import uuid
from collections.abc import AsyncIterator
from typing import Any

import httpx
import pytest
import respx
from fastapi import FastAPI
from sqlalchemy import select, update

from landswell.core.config import Settings
from landswell.db.models import JobFeedback, Preferences, Profile
from landswell.scout.round import make_round
from tests.agent_helpers import PIPELINES, SAUNAS, Opening, set_up
from tests.conftest import TokenFactory, auth
from tests.cv_helpers import GROQ, model_reply
from tests.mail_server import MailServer, mail_server, part
from tests.test_emails import WEB, WHY, here

pytestmark = [pytest.mark.db, pytest.mark.usefixtures("db")]

WANTS = {
    "daily": True,
    "hour": 7,
    "timezone": "Europe/Helsinki",
    "alerts": True,
    "alerts_from": 85,
    "closing": True,
    "interviews": True,
    "weekly": True,
}
ALL_ON = {"daily": True, "alerts": True, "closing": True, "interviews": True, "weekly": True}
ALL_OFF = dict.fromkeys(ALL_ON, False)


@pytest.fixture
def user_id() -> uuid.UUID:
    return uuid.uuid4()


@pytest.fixture
def me(make_token: TokenFactory, user_id: uuid.UUID) -> dict[str, str]:
    return auth(make_token(user_id=user_id, email="mira@example.com"))


@pytest.fixture
async def mail(app: FastAPI, settings: Settings) -> AsyncIterator[MailServer]:
    async with mail_server() as server:
        app.state.settings = server.settings(settings)
        yield server
        app.state.settings = settings


async def one(app: FastAPI, statement: Any) -> Any:
    async with app.state.sessionmaker() as session:
        return await session.scalar(statement)


async def test_settings_from_the_start(client: httpx.AsyncClient, me: dict[str, str]) -> None:
    read = await client.get("/emails/settings", headers=me)
    assert read.json() == {
        **WANTS,
        # No mail account in most tests.
        "available": False,
        "address": "mira@example.com",
        "last": None,
        "tries_left": 3,
    }


async def test_changing_them(app: FastAPI, client: httpx.AsyncClient, me: dict[str, str]) -> None:
    await client.get("/me", headers=me)
    before = await one(app, select(Preferences.updated_at))
    wants = {
        "daily": False,
        "hour": 18,
        "timezone": "Europe/Stockholm",
        "alerts": False,
        "alerts_from": 90,
        "closing": False,
        "interviews": False,
        "weekly": False,
    }
    saved = await client.put("/emails/settings", headers=me, json=wants)
    assert saved.status_code == 200 and saved.json().items() >= wants.items()
    assert (await client.get("/emails/settings", headers=me)).json() == saved.json()
    # Or every job would be scored again for nothing.
    assert await one(app, select(Preferences.updated_at)) == before


@pytest.mark.parametrize(
    ("wrong", "field"),
    [
        ({"timezone": "Mars/Olympus"}, "timezone"),
        ({"hour": 24}, "hour"),
        ({"alerts_from": 20}, "alerts_from"),
    ],
)
async def test_what_cannot_be_saved(
    client: httpx.AsyncClient, me: dict[str, str], wrong: dict[str, Any], field: str
) -> None:
    refused = await client.put("/emails/settings", headers=me, json=WANTS | wrong)
    assert refused.status_code == 422
    assert [each["path"] for each in refused.json()["error"]["fields"]] == [field]


async def test_a_zone_that_only_python_knows(
    client: httpx.AsyncClient, me: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """The database works out whose hour it is, for everyone at once, so it has to know it."""
    monkeypatch.setattr("landswell.api.schemas.available_timezones", lambda: {"Europe/Atlantis"})
    wants = WANTS | {"timezone": "Europe/Atlantis"}
    refused = await client.put("/emails/settings", headers=me, json=wants)
    assert refused.status_code == 422
    assert refused.json()["error"]["fields"] == [
        {"path": "timezone", "message": "We don't know that time zone."}
    ]


async def test_one_to_try(
    app: FastAPI,
    client: httpx.AsyncClient,
    me: dict[str, str],
    user_id: uuid.UUID,
    mail: MailServer,
) -> None:
    found: dict[Opening, int] = await set_up(app, user_id, PIPELINES, SAUNAS)
    picks = [{"job": found[each], "why": WHY} for each in (PIPELINES, SAUNAS)]
    with respx.mock:
        respx.post(GROQ).mock(return_value=model_reply({"plan": "Python", "picks": picks}))
        made = await make_round(app.state.sessionmaker, app.state.settings, user_id, here())
    assert made
    # They don't want this one, and have told us so.
    async with app.state.sessionmaker() as session:
        session.add(JobFeedback(user_id=user_id, job_id=found[SAUNAS], verdict="bad"))
        await session.commit()

    sent = await client.post("/emails/try", headers=me)

    assert sent.status_code == 200, sent.text
    assert sent.json()["tries_left"] == 2
    assert sent.json()["last"]["subject"] == "Data Engineer at Acme"
    assert sent.json()["last"]["sent_at"] and not sent.json()["last"]["error"]
    [got] = mail.got
    assert got["To"] == "mira@example.com"
    plain = part(got, "plain")
    assert "This is what your daily email looks like." in plain and WHY in plain
    assert "Backend Engineer" not in plain and f"{WEB}/agent/{made.run_id}" in plain
    assert "You asked for this one in your settings." in plain


async def test_one_to_try_on_a_quiet_day(
    client: httpx.AsyncClient, me: dict[str, str], mail: MailServer
) -> None:
    for left in (2, 1, 0):
        assert (await client.post("/emails/try", headers=me)).json()["tries_left"] == left
    refused = await client.post("/emails/try", headers=me)
    assert refused.status_code == 429 and refused.json()["error"]["code"] == "daily_limit"
    assert len(mail.got) == 3
    assert mail.got[0]["Subject"] == "Your emails from Landswell arrive"
    assert "on a day like this you wouldn't get one" in part(mail.got[0], "plain")


async def test_when_it_does_not_go_out(
    client: httpx.AsyncClient, me: dict[str, str], mail: MailServer
) -> None:
    mail.refuses["RCPT"] = "550 No such person"
    refused = await client.post("/emails/try", headers=me)
    assert refused.status_code == 502
    said = "It didn't go out. The mail server refused the address."
    assert refused.json()["error"] == {"code": "not_sent", "message": said}
    now = (await client.get("/emails/settings", headers=me)).json()
    assert now["last"]["error"] == "The mail server refused the address."
    # It wasn't their fault, so it doesn't count.
    assert (now["last"]["sent_at"], now["tries_left"]) == (None, 3)


async def test_without_a_mail_account(client: httpx.AsyncClient, me: dict[str, str]) -> None:
    refused = await client.post("/emails/try", headers=me)
    assert refused.status_code == 409 and refused.json()["error"]["code"] == "emails_off"


async def test_the_link_in_an_email(
    app: FastAPI, client: httpx.AsyncClient, me: dict[str, str]
) -> None:
    await client.get("/me", headers=me)
    token = await one(app, select(Preferences.email_token))
    before = await one(app, select(Preferences.updated_at))

    # Mail programs open links to look at them, so that alone changes nothing.
    for _ in range(2):
        assert (await client.get(f"/emails/off/{token}")).json() == ALL_ON
    some = ALL_ON | {"daily": False, "weekly": False}
    off = await client.put(f"/emails/off/{token}", json=some)
    assert off.json() == some
    settings = (await client.get("/emails/settings", headers=me)).json()
    assert settings.items() >= some.items()
    assert await one(app, select(Preferences.updated_at)) == before


async def test_the_button_of_a_mail_program(
    app: FastAPI, client: httpx.AsyncClient, me: dict[str, str]
) -> None:
    """Gmail shows one beside the sender. It asks people first, and then it posts to us."""
    await client.get("/me", headers=me)
    token = await one(app, select(Preferences.email_token))
    stopped = dict(ALL_ON)
    for kind, switch in (
        ("closing", "closing"),
        ("interview", "interviews"),
        ("alert", "alerts"),
        ("week", "weekly"),
        ("daily", "daily"),
    ):
        stopped[switch] = False
        got = await client.post(
            f"/emails/stop/{token}?kind={kind}", data={"List-Unsubscribe": "One-Click"}
        )
        assert (got.status_code, got.json()) == (200, stopped)
    # A program that only knows how to open an address gets the page with the switches.
    opened = await client.get(f"/emails/stop/{token}?kind=daily")
    assert opened.status_code == 307
    assert opened.headers["location"] == f"{WEB}/emails/off?token={token}"
    # The emails to whoever looks after the app have no such button.
    assert (await client.post(f"/emails/stop/{token}?kind=owner")).status_code == 422


async def test_a_link_that_nobody_has(app: FastAPI, client: httpx.AsyncClient) -> None:
    for ask in (
        client.get(f"/emails/off/{uuid.uuid4()}"),
        client.put(f"/emails/off/{uuid.uuid4()}", json=ALL_OFF),
        client.get(f"/emails/stop/{uuid.uuid4()}"),
        client.post(f"/emails/stop/{uuid.uuid4()}?kind=daily"),
    ):
        refused = await ask
        assert refused.status_code == 404
        assert refused.json()["error"]["message"] == "This link doesn't work any more."
    assert (await client.get("/emails/off/1234")).status_code == 422


async def test_nobody_else_is_switched_off(
    app: FastAPI, client: httpx.AsyncClient, me: dict[str, str], make_token: TokenFactory
) -> None:
    other = auth(make_token(user_id=uuid.uuid4(), email="tester@example.com"))
    for person in (me, other):
        await client.get("/me", headers=person)
    async with app.state.sessionmaker() as session:
        token = await session.scalar(
            select(Preferences.email_token)
            .join(Profile, Profile.user_id == Preferences.user_id)
            .where(Profile.email == "mira@example.com")
        )
        await session.execute(update(Preferences).values(alerts_enabled=False))
        await session.commit()
    await client.put(f"/emails/off/{token}", json=ALL_OFF)
    await client.put("/emails/settings", headers=me, json=WANTS | {"daily": False})
    assert (await client.get("/emails/settings", headers=other)).json()["daily"] is True
