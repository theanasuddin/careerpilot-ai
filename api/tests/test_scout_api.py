"""What people see of a daily round: on Today, on the Agent page, and when they ask on."""

import uuid
from datetime import UTC, datetime, timedelta
from functools import partial
from typing import Any
from zoneinfo import ZoneInfo

import httpx
import pytest
import respx
from agents.testing import ScriptedModel
from fastapi import FastAPI
from sqlalchemy import delete, func, select, update

from careerpilot.agent import run
from careerpilot.agent.run import pursue
from careerpilot.core.config import Settings
from careerpilot.db.models import (
    AgentRun,
    Application,
    InternalSetting,
    Job,
    JobFeedback,
    Match,
    Preferences,
    Profile,
    ScoutedJob,
)
from careerpilot.scout.round import make_round
from tests.agent_helpers import FERRIES, PIPELINES, SAUNAS, Opening, says, set_up
from tests.conftest import TokenFactory, auth
from tests.cv_helpers import CLOUDFLARE, GROQ, model_reply

pytestmark = [pytest.mark.db, pytest.mark.usefixtures("db")]

WHY = "They keep a ferry line's bookings running. You built pipelines in Python and Spark."


@pytest.fixture
def user_id() -> uuid.UUID:
    return uuid.uuid4()


@pytest.fixture
def headers(make_token: TokenFactory, user_id: uuid.UUID) -> dict[str, str]:
    return auth(make_token(user_id=user_id))


@pytest.fixture
async def ids(app: FastAPI, user_id: uuid.UUID) -> dict[Opening, int]:
    return await set_up(app, user_id, PIPELINES, SAUNAS, FERRIES)


async def change(app: FastAPI, *statements: Any) -> None:
    async with app.state.sessionmaker() as session:
        for statement in statements:
            await session.execute(statement)
        await session.commit()


async def go(app: FastAPI, settings: Settings, user_id: uuid.UUID, *chosen: int) -> None:
    """A round in which the model picks these."""
    picks = [{"job": job_id, "why": WHY} for job_id in chosen]
    with respx.mock:
        respx.post(GROQ).mock(return_value=model_reply({"plan": "Python", "picks": picks}))
        today = datetime.now(UTC).date()
        assert await make_round(app.state.sessionmaker, settings, user_id, today)


async def test_the_round_on_the_today_page(
    app: FastAPI,
    client: httpx.AsyncClient,
    settings: Settings,
    user_id: uuid.UUID,
    headers: dict[str, str],
    ids: dict[Opening, int],
) -> None:
    assert (await client.get("/agent/picks", headers=headers)).json() is None

    await go(app, settings, user_id, ids[PIPELINES], ids[SAUNAS])

    found = (await client.get("/agent/picks", headers=headers)).json()
    assert (found["text"], found["picked"]) == ("2 new jobs fit you.", 2)
    assert found["looked"] == "Looked through 2 open jobs"
    [first, second] = found["jobs"]
    assert (first["job"]["id"], first["note"]) == (ids[PIPELINES], WHY)
    assert first["job"]["match"]["score"] and first["new"]
    assert second["job"]["id"] == ids[SAUNAS]
    # What they lack for it is ours to say.
    assert second["note"] == f"{WHY} Kubernetes isn't on your profile."

    # The same page lists the best matches under these, without repeating them.
    best = (await client.get("/matches/best", headers=headers)).json()
    assert best["items"] == [] and best["strong"] > 0

    # A job that's gone, or that they've said no to since, isn't there any more. One that they
    # saved stays: it's still one of today's.
    await change(app, update(Job).where(Job.id == ids[SAUNAS]).values(closed_at=func.now()))
    async with app.state.sessionmaker() as session:
        session.add(Application(user_id=user_id, job_id=ids[PIPELINES]))
        await session.commit()
    found = (await client.get("/agent/picks", headers=headers)).json()
    assert [noted["job"]["id"] for noted in found["jobs"]] == [ids[PIPELINES]]
    async with app.state.sessionmaker() as session:
        session.add(JobFeedback(user_id=user_id, job_id=ids[PIPELINES], verdict="bad"))
        await session.commit()
    found = (await client.get("/agent/picks", headers=headers)).json()
    assert found["jobs"] == [] and found["picked"] == 2

    # Yesterday's is no news, and what they haven't decided on is back among the others.
    await change(
        app,
        update(AgentRun).values(created_at=func.now() - timedelta(hours=25)),
        update(Job).values(closed_at=None),
    )
    assert (await client.get("/agent/picks", headers=headers)).json() is None
    best = (await client.get("/matches/best", headers=headers)).json()
    assert [job["id"] for job in best["items"]] == [ids[SAUNAS]]


async def test_when_the_next_round_is(
    app: FastAPI,
    client: httpx.AsyncClient,
    settings: Settings,
    user_id: uuid.UUID,
    headers: dict[str, str],
    ids: dict[Opening, int],
) -> None:
    # The first one begins within a minute.
    here_now = {"email": "mira@example.com", "last_seen_at": func.now()}
    await change(app, update(Profile).values(**here_now))
    found = (await client.get("/agent/next-round", headers=headers)).json()
    # There's no mail server here.
    assert found == {"at": None, "by_email": False}

    await go(app, settings, user_id, ids[PIPELINES])
    here = datetime.now(ZoneInfo("Europe/Helsinki"))
    hour = (here.hour + 2) % 24
    await change(app, update(Preferences).values(digest_hour=hour))
    found = (await client.get("/agent/next-round", headers=headers)).json()
    at = datetime.fromisoformat(found["at"]).astimezone(here.tzinfo)
    assert at.hour == hour and timedelta(0) < at - here < timedelta(hours=25)
    assert (await client.get("/agent/next-round")).status_code == 401


async def test_nobody_elses_round(
    app: FastAPI,
    client: httpx.AsyncClient,
    settings: Settings,
    user_id: uuid.UUID,
    make_token: TokenFactory,
    ids: dict[Opening, int],
) -> None:
    await go(app, settings, user_id, ids[PIPELINES])
    someone = auth(make_token(user_id=uuid.uuid4()))
    assert (await client.get("/agent/picks", headers=someone)).json() is None
    assert (await client.get("/agent", headers=someone)).json()["chats"] == []
    assert (await client.get("/agent/picks")).status_code == 401


async def test_the_round_as_a_chat(
    app: FastAPI,
    client: httpx.AsyncClient,
    settings: Settings,
    user_id: uuid.UUID,
    headers: dict[str, str],
    ids: dict[Opening, int],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    await go(app, settings, user_id, ids[PIPELINES], ids[SAUNAS])

    page = (await client.get("/agent", headers=headers)).json()
    # Nobody asked for it, so it takes none of the day's questions.
    assert page["runs_left"] == page["runs_a_day"]
    [chat] = page["chats"]
    assert chat["scheduled"] and chat["status"] == "done" and chat["questions"] == 1
    [made] = (await client.get(f"/agent/chats/{chat['id']}", headers=headers)).json()["runs"]
    assert made["scheduled"] and made["answer"]["text"] == "2 new jobs fit you."
    assert [step["kind"] for step in made["steps"]] == ["search_jobs", "read_jobs", "pick_jobs"]
    assert made["steps"][0]["found"] == "2 could fit, all of them new"
    assert [job["id"] for job in made["steps"][2]["jobs"]] == [ids[PIPELINES], ids[SAUNAS]]

    # "The first one" is the first one of today.
    script = ScriptedModel([says("It asks for Python, and so does the second one.")])
    monkeypatch.setattr(run, "pursue", partial(pursue, model=script))
    with respx.mock:
        respx.post(GROQ).mock(return_value=model_reply({"about_work": True, "wants": []}))
        asked = await client.post(
            "/agent/runs",
            headers=headers,
            json={"goal": "Why is the first one better?", "chat_id": chat["id"]},
        )
    assert asked.status_code == 200, asked.text
    told = str(script.calls[-1].input)
    assert "Which new jobs are worth my time today?" in told
    assert f"#{ids[PIPELINES]}" in told and "They keep a ferry line's bookings running" in told

    page = (await client.get("/agent", headers=headers)).json()
    assert [(chat["scheduled"], chat["questions"]) for chat in page["chats"]] == [(True, 2)]
    assert page["runs_left"] == page["runs_a_day"] - 1


async def test_a_round_without_picks_is_no_chat(
    app: FastAPI,
    client: httpx.AsyncClient,
    settings: Settings,
    user_id: uuid.UUID,
    headers: dict[str, str],
    ids: dict[Opening, int],
) -> None:
    await go(app, settings, user_id)
    assert (await client.get("/agent", headers=headers)).json()["chats"] == []
    found = (await client.get("/agent/picks", headers=headers)).json()
    assert (found["text"], found["jobs"]) == ("Nothing new fits you today.", [])


async def test_when_someone_was_last_here(
    app: FastAPI, client: httpx.AsyncClient, user_id: uuid.UUID, headers: dict[str, str]
) -> None:
    async def seen() -> tuple[datetime | None, datetime]:
        async with app.state.sessionmaker() as session:
            row = await session.execute(select(Profile.last_seen_at, Profile.updated_at))
            last_seen_at, updated_at = row.one()
            return last_seen_at, updated_at

    await client.get("/me", headers=headers)
    first, changed = await seen()
    assert first and datetime.now(UTC) - first < timedelta(minutes=1)

    # Once an hour is often enough.
    await client.get("/me", headers=headers)
    assert await seen() == (first, changed)
    earlier = first - timedelta(minutes=61)
    await change(app, update(Profile).values(last_seen_at=earlier, updated_at=changed))
    await client.get("/me", headers=headers)
    last, unchanged = await seen()
    # Every score would be worked out again if this counted as a change to the profile.
    assert last and last > earlier and unchanged == changed


async def test_checking_the_picks(
    app: FastAPI, client: httpx.AsyncClient, ids: dict[Opening, int]
) -> None:
    async with app.state.sessionmaker() as session:
        secret = await session.scalar(
            select(InternalSetting.value).where(InternalSetting.key == "tick_secret")
        )
        scores = select(func.count()).select_from(Match)
        before = await session.scalar(scores)
    assert (await client.post("/internal/check-picks", json={})).status_code == 403

    why = "They keep bookings running. You built a booking service in Python and FastAPI."
    with respx.mock:
        groq = respx.post(GROQ).mock(return_value=httpx.Response(500))
        cloudflare = respx.post(CLOUDFLARE).mock(
            return_value=model_reply(
                {"plan": "Python", "picks": [{"job": ids[SAUNAS], "why": why}]}
            )
        )
        response = await client.post(
            "/internal/check-picks",
            json={"model": "Cloudflare"},
            headers={"X-Tick-Secret": secret or ""},
        )
    found = response.json()
    assert response.status_code == 200 and not groq.called and cloudflare.called
    assert found["text"] == "1 new job fits you."
    said = f"{why} Kubernetes isn't on your profile."
    assert found["jobs"] == [f"#{ids[SAUNAS]} Backend Engineer at Borealis, new: {said}"]
    assert found["steps"][-1]["title"] == "Picked 1 for you" and found["tokens"] > 0

    # The made-up person is gone, with their round.
    async with app.state.sessionmaker() as session:
        assert await session.scalar(select(func.count()).select_from(AgentRun)) == 0
        assert await session.scalar(select(func.count()).select_from(ScoutedJob)) == 0
        assert await session.scalar(scores) == before
    await change(app, delete(Profile))
