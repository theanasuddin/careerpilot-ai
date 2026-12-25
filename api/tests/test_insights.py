"""The numbers of the Insights page."""

import uuid
from datetime import UTC, date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import update

from landswell.db.models import Application, ApplicationEvent, Preferences
from landswell.insights import market as rules
from landswell.jobs.search import read_viewer
from landswell.reading.skills import catalog
from tests.agent_helpers import (
    BERLIN,
    FERRIES,
    OPENINGS,
    PIPELINES,
    SALES,
    SAUNAS,
    Opening,
    set_up,
)
from tests.conftest import TokenFactory, auth

pytestmark = [pytest.mark.db, pytest.mark.usefixtures("db")]

STREAMS = Opening("Data Engineer", ("Kafka", "Scala", "Python"), "Helsinki, Finland", "borealis")
LIKELY = Opening("Data Engineer", ("Python", "SQL", "Fluent Finnish"), "Espoo, Finland", "cargo")
APPLIED = date(2026, 11, 2)


@pytest.fixture
def user_id() -> uuid.UUID:
    return uuid.uuid4()


@pytest.fixture
def me(make_token: TokenFactory, user_id: uuid.UUID) -> dict[str, str]:
    return auth(make_token(user_id=user_id))


async def insights(client: httpx.AsyncClient, me: dict[str, str]) -> dict[str, Any]:
    answer = await client.get("/insights", headers=me)
    assert answer.status_code == 200, answer.text
    return answer.json()


async def market(client: httpx.AsyncClient, me: dict[str, str]) -> dict[str, Any]:
    found = (await insights(client, me))["market"]
    assert found is not None
    return found


# What the jobs ask for


async def test_only_jobs_within_reach_count(
    app: FastAPI, client: httpx.AsyncClient, user_id: uuid.UUID, me: dict[str, str]
) -> None:
    await set_up(app, user_id, PIPELINES, STREAMS, SALES, LIKELY, BERLIN)
    found = await market(client, me)

    assert found["open_jobs"] == 5
    # Selling is another line of work, one job needs Finnish and one is in Berlin.
    assert (found["jobs"], found["strong"], found["possible"]) == (2, 1, 1)
    assert found["skills"] == [
        {"skill": "Python", "asked_by": 2, "known": True, "through": None},
        {"skill": "Apache Airflow", "asked_by": 1, "known": True, "through": None},
        {"skill": "Apache Kafka", "asked_by": 1, "known": False, "through": None},
        {"skill": "Apache Spark", "asked_by": 1, "known": True, "through": None},
        {"skill": "Scala", "asked_by": 1, "known": False, "through": None},
        {"skill": "SQL", "asked_by": 1, "known": True, "through": None},
    ]
    assert [gap["skill"] for gap in found["to_learn"]] == ["Apache Kafka", "Scala"]
    assert found["employers"] == [
        {"name": "Acme", "slug": "acme", "strong": 1, "possible": 0},
        {"name": "Borealis", "slug": "borealis", "strong": 0, "possible": 1},
    ]


async def test_what_finnish_would_open(
    app: FastAPI, client: httpx.AsyncClient, user_id: uuid.UUID, me: dict[str, str]
) -> None:
    await set_up(app, user_id, PIPELINES, LIKELY, SALES)
    found = await market(client, me)

    # The sales job needs Finnish too, but Finnish alone wouldn't bring it within reach.
    assert found["languages"] == [{"code": "fi", "jobs": 1, "strong": 1}]
    assert found["finnish"] == {"needed": 1, "plus": 0, "not_asked": 1}


async def test_places_and_verdicts_count(
    app: FastAPI, client: httpx.AsyncClient, user_id: uuid.UUID, me: dict[str, str]
) -> None:
    ids = await set_up(app, user_id, PIPELINES, STREAMS, BERLIN)
    assert (await market(client, me))["jobs"] == 2

    async def prefer(**values: Any) -> None:
        async with app.state.sessionmaker() as session:
            await session.execute(
                update(Preferences).where(Preferences.user_id == user_id).values(**values)
            )
            await session.commit()

    await prefer(only_my_places=False)
    assert (await market(client, me))["jobs"] == 3
    await prefer(excluded_companies=["borealis"])
    assert (await market(client, me))["jobs"] == 2
    await client.put(f"/jobs/{ids[BERLIN]}/feedback", headers=me, json={"verdict": "bad"})
    assert (await market(client, me))["jobs"] == 1


async def test_without_a_profile(client: httpx.AsyncClient, me: dict[str, str]) -> None:
    assert await insights(client, me) == {
        "market": None,
        "progress": {
            "saved": 0,
            "applied": 0,
            "interviews": 0,
            "offers": 0,
            "answered": 0,
            "usual_days": None,
            "waiting": 0,
            "longest": None,
        },
    }


# How far applications got


async def tell(
    app: FastAPI,
    user_id: uuid.UUID,
    job_id: int,
    *moves: tuple[str, int],
    outcome: str | None = None,
) -> uuid.UUID:
    """An application with a history. Each move is a stage and the days since they applied."""
    stage, _ = moves[-1]
    applied = any(name not in ("saved", "closed") for name, _ in moves)
    async with app.state.sessionmaker() as session:
        application = Application(
            user_id=user_id,
            job_id=job_id,
            stage=stage,
            outcome=outcome,
            applied_on=APPLIED if applied else None,
        )
        session.add(application)
        await session.flush()
        for name, days in moves:
            at = datetime(2026, 11, 2, 12, tzinfo=UTC) + timedelta(days=days)
            session.add(
                ApplicationEvent(
                    application_id=application.id,
                    kind="stage",
                    stage=name,
                    outcome=outcome if name == "closed" else None,
                    at=at,
                )
            )
        await session.commit()
        return application.id


async def progress(client: httpx.AsyncClient, me: dict[str, str]) -> dict[str, Any]:
    return (await insights(client, me))["progress"]


async def test_how_far_applications_got(
    app: FastAPI, client: httpx.AsyncClient, user_id: uuid.UUID, me: dict[str, str]
) -> None:
    ids = await set_up(app, user_id, *OPENINGS)
    jobs = iter(ids.values())
    await tell(app, user_id, next(jobs), ("saved", -1))
    waiting = await tell(app, user_id, next(jobs), ("saved", -1), ("applied", 0))
    interview = ("applied", 0), ("interview", 9)
    await tell(app, user_id, next(jobs), *interview, ("closed", 20), outcome="rejected")
    await tell(app, user_id, next(jobs), ("applied", 0), ("closed", 5), outcome="rejected")
    await tell(app, user_id, next(jobs), ("applied", 0), ("closed", 60), outcome="no_answer")
    await tell(app, user_id, next(jobs), ("applied", 0), ("offer", 14))
    found = await progress(client, me)

    assert (found["saved"], found["applied"], found["interviews"], found["offers"]) == (6, 5, 2, 1)
    # Nine days to an interview, five to a no and fourteen to an offer.
    assert (found["answered"], found["usual_days"]) == (3, 9)
    assert found["waiting"] == 1
    assert found["longest"]["application_id"] == str(waiting)
    assert found["longest"]["title"] == FERRIES.title
    assert found["longest"]["employer"] == "Acme"
    # Days are counted where they live.
    here = datetime.now(ZoneInfo("Europe/Helsinki")).date()
    assert found["longest"]["days"] == (here - APPLIED).days


async def test_an_application_that_was_moved_back(
    app: FastAPI, client: httpx.AsyncClient, user_id: uuid.UUID, me: dict[str, str]
) -> None:
    """Someone dragged a card too far and put it back."""
    ids = await set_up(app, user_id, SAUNAS)
    moves = ("applied", 0), ("offer", 1), ("applied", 1)
    await tell(app, user_id, ids[SAUNAS], *moves)
    found = await progress(client, me)

    assert (found["applied"], found["interviews"], found["offers"]) == (1, 0, 0)
    assert (found["answered"], found["waiting"]) == (0, 1)


async def test_an_offer_without_the_steps_before(
    app: FastAPI, client: httpx.AsyncClient, user_id: uuid.UUID, me: dict[str, str]
) -> None:
    ids = await set_up(app, user_id, SAUNAS, FERRIES)
    await tell(app, user_id, ids[SAUNAS], ("saved", 0), ("closed", 8), outcome="accepted")
    await tell(app, user_id, ids[FERRIES], ("saved", 0), ("closed", 8), outcome="withdrawn")
    found = await progress(client, me)

    assert (found["saved"], found["applied"], found["interviews"], found["offers"]) == (2, 1, 1, 1)
    # Nobody knows when they applied, so nobody can say how long the answer took.
    assert (found["answered"], found["waiting"]) == (0, 0)


async def test_nobody_sees_anothers_numbers(
    app: FastAPI, client: httpx.AsyncClient, make_token: TokenFactory, user_id: uuid.UUID
) -> None:
    ids = await set_up(app, user_id, SAUNAS)
    await tell(app, user_id, ids[SAUNAS], ("applied", 0))
    found = await insights(client, auth(make_token(user_id=uuid.uuid4())))
    assert found["market"] is None and found["progress"]["saved"] == 0


# The jobs behind a skill


async def test_jobs_that_ask_for_a_skill(
    app: FastAPI, client: httpx.AsyncClient, user_id: uuid.UUID, me: dict[str, str]
) -> None:
    ids = await set_up(app, user_id, PIPELINES, STREAMS, LIKELY, BERLIN)

    async def asking(*skills: str, **more: Any) -> set[int]:
        answer = await client.get("/jobs", headers=me, params={"skill": list(skills), **more})
        found = answer.json()
        assert found["total"] == len(found["items"])
        return {job["id"] for job in found["items"]}

    assert await asking("Python") == {ids[PIPELINES], ids[STREAMS], ids[LIKELY]}
    # Any way of writing it will do, and each of the skills has to be asked for.
    assert await asking("kafka") == {ids[STREAMS]}
    assert await asking("Python", "Airflow") == {ids[PIPELINES]}
    assert await asking("Falconry") == set()

    # As many as the bar on the Insights page says, and the ones in other places if they like.
    assert await asking("Python", within_reach=True) == {ids[PIPELINES], ids[STREAMS]}
    [python] = [s for s in (await market(client, me))["skills"] if s["skill"] == "Python"]
    assert python["asked_by"] == 2
    everywhere = await asking("Python", within_reach=True, places="all")
    assert everywhere == {ids[PIPELINES], ids[STREAMS], ids[BERLIN]}


async def test_a_skill_by_the_names_of_its_parts(
    app: FastAPI, client: httpx.AsyncClient, user_id: uuid.UUID, me: dict[str, str]
) -> None:
    """An ad that says EKS asks for Kubernetes."""
    clusters = Opening("Data Engineer", ("Python", "EKS"), "Helsinki, Finland", "borealis")
    ids = await set_up(app, user_id, PIPELINES, clusters)

    answer = await client.get("/jobs", headers=me, params={"skill": "Kubernetes"})
    assert [job["id"] for job in answer.json()["items"]] == [ids[clusters]]
    asked = {s["skill"]: s["asked_by"] for s in (await market(client, me))["skills"]}
    assert asked["Kubernetes"] == 1


async def test_a_skill_that_comes_with_one_of_theirs(
    app: FastAPI, client: httpx.AsyncClient, user_id: uuid.UUID, me: dict[str, str]
) -> None:
    """It counts as theirs. Their profile doesn't name it, so it says which one stands for it."""
    queries = Opening("Data Engineer", ("Python", "Spark SQL"), "Helsinki, Finland", "borealis")
    ids = await set_up(app, user_id, queries)

    asked = {s["skill"]: s for s in (await market(client, me))["skills"]}
    assert (asked["Spark SQL"]["known"], asked["Spark SQL"]["through"]) == (True, "Apache Spark")
    assert asked["Apache Spark"]["through"] is None
    job = (await client.get(f"/jobs/{ids[queries]}", headers=me)).json()
    named = {skill["name"]: (skill["have"], skill["through"]) for skill in job["skills"]}
    assert (named["Python"], named["Spark SQL"]) == ((True, None), (True, "Apache Spark"))


async def test_what_jobs_often_ask_for(
    app: FastAPI, user_id: uuid.UUID, monkeypatch: pytest.MonkeyPatch
) -> None:
    await set_up(app, user_id, PIPELINES, STREAMS, SALES, BERLIN)
    async with app.state.sessionmaker() as session:
        viewer = await read_viewer(session, user_id)
        # Two jobs within reach say nothing about the others, so it could be any skill.
        assert set(await rules.often_asked(session, viewer)) == set(catalog().skills)
        monkeypatch.setattr(rules, "ENOUGH", 2)
        assert (await rules.often_asked(session, viewer))[0] == "python"
        monkeypatch.setattr(rules, "OFTEN", 0.6)
        assert await rules.often_asked(session, viewer) == ["python"]
