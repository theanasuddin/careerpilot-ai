"""Messages from people who use the app: how they reach whoever looks after it."""

import uuid
from collections.abc import AsyncIterator
from datetime import timedelta
from typing import Any

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import func, update

from landswell.core.config import Settings
from landswell.db.models import DailyUsage, Email, Profile
from landswell.emails.message import browser_of
from landswell.emails.outbox import GOOD_FOR
from tests.conftest import TokenFactory, auth
from tests.mail_server import MailServer, mail_server, part
from tests.test_emails import WEB, change, the_email, tick

CHROME = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/143.0.0.0 Safari/537.36"
)
MESSAGE = "The score of this job looks too high.\nIt needs <five> years, and I have two."
SAID = {"message": MESSAGE, "page": "/jobs/7", "window": [1280, 720]}


@pytest.fixture
def me(make_token: TokenFactory) -> dict[str, str]:
    token = make_token(user_id=uuid.uuid4(), email="mira@example.com")
    return auth(token) | {"User-Agent": CHROME}


@pytest.fixture
async def mail(app: FastAPI, settings: Settings) -> AsyncIterator[MailServer]:
    async with mail_server() as server:
        ours = server.settings(settings).model_copy(update={"owner_email": "owner@example.com"})
        app.state.settings = ours
        yield server
        app.state.settings = settings


async def send_them(app: FastAPI) -> None:
    """For someone who's been here for a while. New people get a welcome as well."""
    await change(app, update(Profile).values(created_at=func.now() - timedelta(days=30)))
    await tick(app, app.state.settings)


@pytest.mark.db
@pytest.mark.usefixtures("db")
async def test_it_goes_to_the_owner_and_the_answer_to_them(
    app: FastAPI, client: httpx.AsyncClient, me: dict[str, str], mail: MailServer
) -> None:
    await client.get("/me", headers=me)
    await change(app, update(Profile).values(full_name="Mira Lind"))

    sent = await client.post("/messages", headers=me, json=SAID)

    assert sent.status_code == 204, sent.text
    await send_them(app)
    [got] = mail.got
    assert (got["To"], got["Reply-To"]) == ("owner@example.com", "mira@example.com")
    assert got["Subject"] == (
        "Feedback from Mira Lind: The score of this job looks too high. It needs <five>\u2026"
    )
    # That link would stop their emails, not the owner's.
    assert got["List-Unsubscribe"] is None
    assert part(got, "plain").partition("\n")[0] == "Mira Lind wrote to you"
    assert part(got, "plain").endswith(
        f"""\
From /jobs/7, with Chrome 143 on Windows, in a window of 1280 by 720.

{MESSAGE}

Open that page:
{WEB}/jobs/7

--
Answer this email, and your answer goes to mira@example.com.
"""
    )
    assert "looks too high.<br>It needs &lt;five&gt; years" in part(got, "html")
    # Their settings are about the emails that they get.
    assert (await client.get("/emails/settings", headers=me)).json()["last"] is None


@pytest.mark.db
@pytest.mark.usefixtures("db")
async def test_it_waits_for_a_mail_server_that_is_down(
    app: FastAPI, client: httpx.AsyncClient, me: dict[str, str], mail: MailServer
) -> None:
    await client.post("/messages", headers=me, json=SAID)
    long_ago = func.now() - GOOD_FOR - timedelta(days=1)
    await change(app, update(Email).values(created_at=long_ago))
    await send_them(app)
    assert len(mail.got) == 1
    email = await the_email(app)
    assert email and email.status == "sent"


@pytest.mark.db
@pytest.mark.usefixtures("db")
async def test_so_many_a_day(
    app: FastAPI, client: httpx.AsyncClient, me: dict[str, str], mail: MailServer
) -> None:
    assert (await client.post("/messages", headers=me, json=SAID)).status_code == 204
    await change(app, update(DailyUsage).values(used=10))
    refused = await client.post("/messages", headers=me, json=SAID)
    assert refused.status_code == 429
    assert refused.json()["error"] == {
        "code": "daily_limit",
        "message": "You've sent 10 today. Try again tomorrow.",
    }
    assert mail.got == []
    await send_them(app)
    assert len(mail.got) == 1


@pytest.mark.db
@pytest.mark.usefixtures("db")
async def test_when_there_is_nobody_to_send_it_to(
    app: FastAPI, client: httpx.AsyncClient, me: dict[str, str], mail: MailServer
) -> None:
    app.state.settings = mail.settings(app.state.settings).model_copy(update={"owner_email": None})
    refused = await client.post("/messages", headers=me, json=SAID)
    assert refused.status_code == 409 and refused.json()["error"]["code"] == "emails_off"


@pytest.mark.parametrize(
    ("wrong", "field"),
    [
        ({"message": "  no "}, "message"),
        ({"page": "https://example.com"}, "page"),
        ({"window": [0, 720]}, "window.0"),
    ],
)
async def test_what_cannot_be_sent(
    client: httpx.AsyncClient, me: dict[str, str], wrong: dict[str, Any], field: str
) -> None:
    refused = await client.post("/messages", headers=me, json=SAID | wrong)
    assert refused.status_code == 422
    assert [each["path"] for each in refused.json()["error"]["fields"]] == [field]


@pytest.mark.parametrize(
    ("user_agent", "reads"),
    [
        (CHROME, "Chrome 143 on Windows"),
        (f"{CHROME} Edg/143.0.0.0", "Edge 143 on Windows"),
        (
            "Mozilla/5.0 (iPhone; CPU iPhone OS 19_1 like Mac OS X) AppleWebKit/605.1.15 "
            "(KHTML, like Gecko) Version/19.1 Mobile/15E148 Safari/604.1",
            "Safari 19 on an iPhone",
        ),
        (
            "Mozilla/5.0 (X11; Linux x86_64; rv:145.0) Gecko/20100101 Firefox/145.0",
            "Firefox 145 on Linux",
        ),
        ("", "another browser"),
    ],
)
def test_browsers_in_words(user_agent: str, reads: str) -> None:
    assert browser_of(user_agent) == reads
