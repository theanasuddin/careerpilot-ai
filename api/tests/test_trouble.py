"""What keeps going wrong in the background, and who hears about it."""

import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
import pytest
import respx
from fastapi import FastAPI
from sqlalchemy import delete, update

from careerpilot.core.config import Settings
from careerpilot.db.models import Company, Email, InternalSetting, ModelCall, Task
from careerpilot.emails.owner import put_report, queue_report
from careerpilot.emails.send import REFUSED_ADDRESS
from careerpilot.tasks.tick import run_tick
from careerpilot.tasks.trouble import SILENT, Trouble, find_trouble
from tests.mail_server import MailServer, mail_server, part

pytestmark = [pytest.mark.db, pytest.mark.usefixtures("db")]

NOW = datetime(2026, 12, 23, 9, 0, tzinfo=UTC)
HOUR, DAY = timedelta(hours=1), timedelta(days=1)


@pytest.fixture
async def mail() -> AsyncIterator[MailServer]:
    async with mail_server() as server:
        yield server


async def add(app: FastAPI, *rows: Any) -> None:
    async with app.state.sessionmaker() as session:
        session.add_all(rows)
        await session.commit()


async def change(app: FastAPI, *statements: Any) -> None:
    async with app.state.sessionmaker() as session:
        for statement in statements:
            await session.execute(statement)
        await session.commit()


async def trouble(app: FastAPI, now: datetime = NOW) -> list[Trouble]:
    async with app.state.sessionmaker() as session:
        return await find_trouble(session, now)


async def report(app: FastAPI, now: datetime = NOW) -> Email | None:
    async with app.state.sessionmaker() as session:
        email_id = await put_report(session, now)
        return await session.get(Email, email_id) if email_id else None


def board(name: str, *, read: timedelta | None = HOUR, error: str | None = None) -> Company:
    return Company(
        slug=name.lower(),
        name=name,
        ats="greenhouse",
        board_token=name.lower(),
        on_watchlist=True,
        last_success_at=NOW - read if read else None,
        last_error=error,
        created_at=NOW - 30 * DAY,
    )


def failed(kind: str, error: str, ago: timedelta = HOUR) -> Task:
    return Task(
        kind=kind,
        status="failed",
        last_error=error,
        finished_at=NOW - ago,
        idempotency_key=str(uuid.uuid4()),
    )


def called(status: str, model: str = "@cf/openai/gpt-oss-120b", error: str = "") -> ModelCall:
    return ModelCall(
        purpose="pick_jobs",
        provider="cloudflare",
        model=model,
        status=status,
        error=error,
        created_at=NOW - HOUR,
    )


# What counts as trouble


async def test_boards_that_nobody_could_read_for_a_day(app: FastAPI) -> None:
    moved = board("Moved", read=2 * DAY, error="Greenhouse has no job board called 'moved'.")
    gone = board("Gone", read=5 * DAY)
    gone.on_watchlist = False
    await add(app, board("Fine"), moved, gone, board("Never", read=None, error="Nothing\nmore"))
    assert await trouble(app) == [
        Trouble(
            "board:moved",
            "We can't read the jobs at Moved",
            "Not since 21 December. The last error: Greenhouse has no job board called 'moved'.",
        ),
        Trouble(
            "board:never",
            "We can't read the jobs at Never",
            "It has never worked. The last error: Nothing",
        ),
    ]
    # Several at once are one piece of news.
    await change(app, update(Company).values(last_success_at=NOW - 2 * DAY))
    await add(app, board("Alpha", read=2 * DAY))
    [found] = await trouble(app)
    assert found.key == "boards" and found.title == "We can't read 4 of 4 job boards"
    assert found.text.startswith("Alpha, Fine, Moved and others. The last error: Greenhouse")


async def test_tasks_that_failed_for_good(app: FastAPI) -> None:
    await add(
        app,
        failed("send_email", "The mail server refused the address."),
        failed("daily_round", "KeyError: 'answer'"),
        failed("daily_round", "An older one", ago=2 * HOUR),
        # Yesterday's news, a board, and ads that nobody has to have in English.
        failed("read_cv", "Broken", ago=DAY + HOUR),
        failed("fetch_board", "Gone"),
        *(failed("english_ad", "The models are busy.") for _ in range(4)),
        Task(kind="send_email", idempotency_key="1"),
    )
    found = {each.key: (each.title, each.text) for each in await trouble(app)}
    assert found == {
        "task:send_email": (
            "An email didn't go out",
            "The last error: The mail server refused the address.",
        ),
        "task:daily_round": ("2 daily rounds failed", "The last error: KeyError: 'answer'"),
    }
    await add(app, failed("english_ad", "The models are busy."), failed("new_kind", ""))
    titles = [each.title for each in await trouble(app)]
    assert "5 ads couldn't be put into English" in titles and "new_kind failed" in titles


async def test_a_model_that_gives_no_answers(app: FastAPI) -> None:
    await add(
        app,
        *(called("refused", error="No such model") for _ in range(3)),
        # Bad luck once, used up for the day, and two that aren't enough to say.
        *(called("timeout", "gemma") for _ in range(5)),
        called("ok", "gemma"),
        *(called("rate_limited", "qwen") for _ in range(5)),
        *(called("bad_answer", "llama") for _ in range(2)),
    )
    assert await trouble(app) == [
        Trouble(
            "model:cloudflare/@cf/openai/gpt-oss-120b",
            "gpt-oss-120b on Cloudflare gives no answers",
            "Asked 3 times in a day. The last error: No such model",
        )
    ]


async def test_a_database_that_fills_up(app: FastAPI, monkeypatch: pytest.MonkeyPatch) -> None:
    assert await trouble(app) == []
    monkeypatch.setattr("careerpilot.tasks.trouble.GETTING_FULL", 1)
    [found] = await trouble(app)
    assert found.key == "database" and " MB, and 500 MB are free." in found.text


# The email about it


async def test_the_same_trouble_comes_up_once_a_week(app: FastAPI) -> None:
    assert await report(app) is None

    await add(app, board("Moved", read=2 * DAY, error="No such board."))
    email = await report(app)
    assert email and (email.kind, email.user_id) == ("owner", None)
    assert email.subject == "CareerPilot: We can't read the jobs at Moved"
    assert "Something needs a look\nWednesday 23 December\n" in email.plain
    assert "Not since 21 December. The last error: No such board." in email.plain
    assert "deploy.md#when-something-fails" in email.plain
    assert await report(app, NOW + DAY) is None

    # Something else is news, and then the email has all of it.
    await add(app, board("Lost", read=3 * DAY))
    both = await report(app, NOW + 2 * DAY)
    assert both and both.subject == "CareerPilot: 2 things need a look"
    assert "at Moved" in both.plain and "at Lost" in both.plain
    assert await report(app, NOW + 3 * DAY) is None
    assert await report(app, NOW + 10 * DAY)

    # Fixed, and broken again.
    fixed = update(Company).values(last_success_at=NOW + 11 * DAY)
    await change(app, fixed)
    assert await report(app, NOW + 11 * DAY) is None
    assert await report(app, NOW + 13 * DAY)


async def test_a_look_once_a_day(app: FastAPI) -> None:
    async with app.state.sessionmaker() as session:
        assert not await queue_report(session, NOW.replace(hour=5, minute=59))
        assert await queue_report(session, NOW.replace(hour=6))
        assert not await queue_report(session, NOW)
        assert await queue_report(session, NOW + DAY)


async def test_the_scheduler_does_it(
    app: FastAPI,
    client: httpx.AsyncClient,
    settings: Settings,
    mail: MailServer,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("careerpilot.emails.owner.FROM_HOUR_UTC", 0)
    ours = mail.settings(settings)
    lost = failed("daily_round", "KeyError: 'answer'")
    lost.finished_at = datetime.now(UTC)
    await add(app, lost)

    async def tick(settings: Settings) -> None:
        with respx.mock(assert_all_called=False) as net:
            net.route().mock(return_value=httpx.Response(404))
            await run_tick(app.state.sessionmaker, settings=settings, budget_seconds=5)

    # With nobody to tell, there's nothing to do.
    await tick(ours)
    assert mail.got == []
    await tick(ours.model_copy(update={"owner_email": "owner@example.com"}))
    [got] = mail.got
    assert got["To"] == "owner@example.com"
    assert got["Subject"] == "CareerPilot: A daily round failed"
    # There's nothing to stop: it's their own app.
    assert got["List-Unsubscribe"] is None and "Stop these" not in part(got, "plain")


# From outside


async def test_whether_the_scheduler_still_runs(app: FastAPI, client: httpx.AsyncClient) -> None:
    silent = await client.get("/health/scheduler")
    assert silent.status_code == 503
    assert silent.json()["error"]["message"] == "The scheduler hasn't run yet."

    with respx.mock(assert_all_called=False) as net:
        net.route().mock(return_value=httpx.Response(404))
        await run_tick(app.state.sessionmaker, budget_seconds=0)
    assert (await client.get("/health/scheduler")).json()["status"] == "ok"

    long_ago = datetime.now(UTC) - SILENT - timedelta(minutes=1)
    last = update(InternalSetting).where(InternalSetting.key == "last_tick")
    await change(app, last.values(value=long_ago.isoformat()), delete(Task))
    silent = await client.get("/health/scheduler")
    assert silent.status_code == 503 and "hasn't run since" in silent.json()["error"]["message"]


async def test_whether_emails_go_out(app: FastAPI, client: httpx.AsyncClient) -> None:
    now = datetime.now(UTC)
    numbers = iter(range(99))

    def email(hours: float, status: str, error: str | None = None) -> Email:
        return Email(
            kind="owner",
            key=f"owner:{next(numbers)}",
            status=status,
            error=error,
            subject="One",
            plain="One",
            html="One",
            created_at=now - timedelta(hours=hours),
        )

    async def said() -> str:
        answer = await client.get("/health/emails")
        assert answer.status_code == (200 if answer.json().get("status") == "ok" else 503)
        return "ok" if answer.is_success else answer.json()["error"]["message"]

    # Nothing yet, then only old trouble, and one that's still waiting for its turn.
    assert await said() == "ok"
    await add(app, email(30, "failed", "We couldn't reach the mail server."), email(0, "ready"))
    assert await said() == "ok"

    # One that's being tried again counts as well.
    await add(app, email(5, "sent"), email(4, "ready", "We couldn't reach the mail server."))
    assert await said() == "The last email didn't go out. We couldn't reach the mail server."
    # Once one got through, all is well. An address that doesn't exist only concerns one person.
    await add(app, email(3, "sent"), email(2, "failed", REFUSED_ADDRESS))
    assert await said() == "ok"
