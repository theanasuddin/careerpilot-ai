"""An email right away about a new job that fits very well: who gets one when, and about what."""

import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import httpx
import pytest
import respx
from fastapi import FastAPI
from sqlalchemy import delete, func, select, update

from landswell.core.config import Settings
from landswell.db.models import (
    AgentRun,
    Email,
    Job,
    JobFeedback,
    Match,
    Preferences,
    Profile,
    ScoutedJob,
    Task,
)
from landswell.jobs.search import read_viewer
from landswell.scout.alert import APART, LATELY, look, queue_alerts
from landswell.tasks.errors import TaskError
from landswell.tasks.tick import run_tick
from tests.agent_helpers import FERRIES, OLD, PIPELINES, SAUNAS, Opening, add_round, set_up
from tests.cv_helpers import CLOUDFLARE, GROQ, model_reply
from tests.mail_server import MailServer, mail_server, part

pytestmark = [pytest.mark.db, pytest.mark.usefixtures("db")]

HERE = ZoneInfo("Europe/Helsinki")
NOON = datetime.now(HERE).replace(hour=12, minute=5, second=0, microsecond=0)
WHY = "They keep a ferry line's bookings running. You built pipelines in Python and Spark."
BUSY = httpx.Response(429, json={"error": {"message": "Slow down"}}, headers={"retry-after": "600"})


@pytest.fixture
def user_id() -> uuid.UUID:
    return uuid.uuid4()


@pytest.fixture
async def mail() -> AsyncIterator[MailServer]:
    async with mail_server() as server:
        yield server


@pytest.fixture
async def ids(app: FastAPI, user_id: uuid.UUID) -> dict[Opening, int]:
    """Two of these fit well, and the scores are there."""
    found = await set_up(app, user_id, PIPELINES, SAUNAS, FERRIES, OLD)
    await add_round(app, user_id)
    async with app.state.sessionmaker() as session:
        await read_viewer(session, user_id)
        await session.commit()
    await change(
        app,
        update(Profile).values(email="mira@example.com", created_at=NOON - timedelta(days=30)),
        update(Preferences).values(alert_threshold=85, weekly_enabled=False),
        update(Match).values(score=60),
        update(Match).where(Match.job_id == found[PIPELINES]).values(score=92),
        update(Match).where(Match.job_id == found[SAUNAS]).values(score=86),
        update(Job).values(first_seen_at=NOON - timedelta(hours=2, minutes=25)),
    )
    return found


async def change(app: FastAPI, *statements: Any) -> None:
    async with app.state.sessionmaker() as session:
        for statement in statements:
            await session.execute(statement)
        await session.commit()


async def queued(app: FastAPI, now: datetime = NOON) -> int:
    """How many people it's worth looking for, without leaving anything behind."""
    async with app.state.sessionmaker() as session:
        return await queue_alerts(session, now)


async def the_email(app: FastAPI) -> Email | None:
    async with app.state.sessionmaker() as session:
        return await session.scalar(select(Email).where(Email.kind == "alert"))


async def looked_at(app: FastAPI) -> dict[int, bool]:
    """The jobs we've looked at for them, and whether we picked them."""
    async with app.state.sessionmaker() as session:
        rows = await session.scalars(select(ScoutedJob))
        return {row.job_id: row.picked_at is not None for row in rows}


def picks(*chosen: int) -> httpx.Response:
    return model_reply({"plan": "Python", "picks": [{"job": id, "why": WHY} for id in chosen]})


# Whose turn it is


async def test_a_look_as_soon_as_something_fits_very_well(
    app: FastAPI, ids: dict[Opening, int]
) -> None:
    async with app.state.sessionmaker() as session:
        assert await queue_alerts(session, NOON) == 1
        # Once an hour is enough.
        assert await queue_alerts(session, NOON + timedelta(minutes=50)) == 0
        assert await queue_alerts(session, NOON + timedelta(hours=1)) == 1
    # Not at night.
    assert await queued(app, NOON.replace(hour=7, minute=59)) == 0
    assert await queued(app, NOON.replace(hour=8, minute=0)) == 1
    assert await queued(app, NOON.replace(hour=20, minute=59)) == 1
    assert await queued(app, NOON.replace(hour=21, minute=0)) == 0
    # It's still morning where they are.
    await change(app, update(Preferences).values(timezone="America/New_York"))
    assert await queued(app, NOON) == 0


async def test_the_jobs_of_the_day_come_first(app: FastAPI, ids: dict[Opening, int]) -> None:
    """Someone who has just set everything up hears of the first round before anything else."""
    await change(app, delete(AgentRun))
    assert await queued(app) == 0


async def test_no_look_when_there_is_nothing_to_find(
    app: FastAPI, user_id: uuid.UUID, ids: dict[Opening, int]
) -> None:
    async def with_(*statements: Any) -> int:
        await change(app, *statements)
        return await queued(app)

    wants = update(Preferences)
    assert await with_(wants.values(alert_threshold=93)) == 0
    assert await with_(wants.values(alert_threshold=92)) == 1
    assert await with_(wants.values(alerts_enabled=False)) == 0
    assert await with_(wants.values(alerts_enabled=True), update(Profile).values(email=None)) == 0
    assert await with_(update(Profile).values(email="mira@example.com")) == 1
    # It was there for this morning's round, which had its look.
    seen = update(Job).values(first_seen_at=NOON - LATELY - timedelta(minutes=1))
    assert await with_(seen) == 0
    assert await with_(update(Job).values(first_seen_at=NOON)) == 1
    # New to us, but the employer has had it for a while.
    assert await with_(update(Job).values(listed_at=NOON - timedelta(days=8))) == 0
    assert await with_(update(Job).values(listed_at=NOON - timedelta(days=3))) == 1
    async with app.state.sessionmaker() as session:
        session.add(ScoutedJob(user_id=user_id, job_id=ids[PIPELINES]))
        await session.commit()
    assert await queued(app) == 0


async def test_not_right_after_another_email(
    app: FastAPI, user_id: uuid.UUID, ids: dict[Opening, int]
) -> None:
    async def add(row: Any) -> None:
        async with app.state.sessionmaker() as session:
            session.add(row)
            await session.commit()

    sent = {"user_id": user_id, "subject": "", "plain": "", "html": "", "created_at": NOON}
    await add(Email(kind="daily", key="1", **sent))
    assert await queued(app, NOON) == 1
    await add(Email(kind="alert", key="2", **sent))
    assert await queued(app, NOON + APART - timedelta(minutes=1)) == 0
    assert await queued(app, NOON + APART) == 1

    # Today's round is still waiting for a model, and it gets to pick first.
    await change(app, delete(Email))
    waiting = Task(kind="daily_round", payload={"user_id": str(user_id)}, idempotency_key="1")
    await add(waiting)
    assert await queued(app) == 0
    await change(app, update(Task).values(status="done"))
    assert await queued(app) == 1


# The email


@respx.mock
async def test_the_email(
    app: FastAPI, settings: Settings, user_id: uuid.UUID, ids: dict[Opening, int]
) -> None:
    asked = respx.post(GROQ).mock(return_value=picks(ids[PIPELINES], ids[SAUNAS]))
    assert await look(app.state.sessionmaker, settings, user_id, now=NOON)

    question = asked.calls.last.request.content.decode()
    # The others don't score high enough.
    assert f"#{ids[PIPELINES]} " in question and f"#{ids[FERRIES]} " not in question
    email = await the_email(app)
    assert email and email.status == "ready"
    assert email.subject == "New: Data Engineer at Acme, and 1 more"
    assert "2 new jobs that fit you well\n" in email.plain and WHY in email.plain
    assert "We found the first one today at 9:40." in email.plain
    assert f"http://localhost:3000/jobs/{ids[PIPELINES]}" in email.plain
    assert "when a new job scores 85 or more, at most every four hours." in email.plain
    assert "/emails/off?token=" in email.plain and "Ask about" not in email.plain
    assert "Open the ad: https://" in email.plain
    assert await looked_at(app) == {ids[PIPELINES]: True, ids[SAUNAS]: True}
    async with app.state.sessionmaker() as session:
        # There's no chat about it, only the round from long ago.
        assert await session.scalar(select(func.count()).select_from(AgentRun)) == 1

    # The same jobs never come up again.
    later = NOON + timedelta(hours=5)
    assert await queued(app, later) == 0
    assert await look(app.state.sessionmaker, settings, user_id, now=later) is None


@respx.mock
async def test_the_model_may_say_no(
    app: FastAPI, settings: Settings, user_id: uuid.UUID, ids: dict[Opening, int]
) -> None:
    respx.post(GROQ).mock(return_value=picks())
    assert await look(app.state.sessionmaker, settings, user_id, now=NOON) is None
    assert await the_email(app) is None
    assert await looked_at(app) == {ids[PIPELINES]: False, ids[SAUNAS]: False}
    assert await queued(app, NOON + timedelta(hours=1)) == 0


@respx.mock
async def test_when_every_model_is_busy(
    app: FastAPI, settings: Settings, user_id: uuid.UUID, ids: dict[Opening, int]
) -> None:
    respx.post(GROQ).mock(return_value=BUSY)
    respx.post(CLOUDFLARE).mock(return_value=BUSY)
    # One of them they've settled already.
    async with app.state.sessionmaker() as session:
        session.add(JobFeedback(user_id=user_id, job_id=ids[SAUNAS], verdict="good"))
        await session.commit()
    with pytest.raises(TaskError) as busy:
        await look(app.state.sessionmaker, settings, user_id, now=NOON)
    assert busy.value.retry_at and await looked_at(app) == {}

    assert await look(app.state.sessionmaker, settings, user_id, now=NOON, attempt=3)
    email = await the_email(app)
    assert email and email.subject == "New: Data Engineer at Acme"
    assert "A new job that fits you well\n" in email.plain
    assert "We found it today at 9:40." in email.plain


@respx.mock
async def test_too_late_to_look(
    app: FastAPI, settings: Settings, user_id: uuid.UUID, ids: dict[Opening, int]
) -> None:
    """A model kept it waiting, and meanwhile it's evening or they've changed their mind."""
    respx.post(GROQ).mock(return_value=picks(ids[PIPELINES]))
    sessions = app.state.sessionmaker
    assert await look(sessions, settings, user_id, now=NOON.replace(hour=21)) is None
    await change(app, update(Preferences).values(alerts_enabled=False))
    assert await look(sessions, settings, user_id, now=NOON) is None
    assert await look(sessions, settings, uuid.uuid4(), now=NOON) is None
    assert await looked_at(app) == {}


async def test_the_scheduler_does_it(
    app: FastAPI,
    settings: Settings,
    mail: MailServer,
    user_id: uuid.UUID,
    ids: dict[Opening, int],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Whatever the time is where the tests run.
    monkeypatch.setattr("landswell.scout.alert.FROM", 0)
    monkeypatch.setattr("landswell.scout.alert.UNTIL", 24)
    await change(
        app,
        update(Preferences).values(digest_enabled=False),
        update(Job).values(first_seen_at=datetime.now(UTC) - timedelta(minutes=5)),
        delete(Task),
    )
    with respx.mock:
        respx.post(GROQ).mock(return_value=picks(ids[PIPELINES]))
        respx.route().mock(return_value=httpx.Response(404))
        # Without a mail server there's nothing to do.
        idle = await run_tick(app.state.sessionmaker, settings=settings, budget_seconds=0)
        assert idle.alerts == 0
        ours = mail.settings(settings)
        summary = await run_tick(app.state.sessionmaker, settings=ours, budget_seconds=5)

    assert summary.alerts == 1
    [got] = mail.got
    assert got["Subject"] == "New: Data Engineer at Acme"
    assert WHY in part(got, "plain") and "A new job that fits you well" in part(got, "html")
