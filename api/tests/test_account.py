"""An account as a whole: a file with everything in it, and what's left once it's deleted."""

import json
import uuid
from collections.abc import AsyncIterator, Iterator
from datetime import date
from typing import Any

import httpx
import pytest
import respx
from fastapi import FastAPI
from sqlalchemy import func, select, text

from landswell.account.export import INSIDE, LEFT_OUT, NAMES, NOT_THEIRS, OWNERS
from landswell.db.models import (
    AgentRun,
    AgentStep,
    Application,
    ApplicationText,
    Base,
    Interview,
    InterviewPrep,
    InterviewQuestion,
    InterviewTry,
    Job,
    ModelCall,
    Preferences,
    Profile,
    Task,
)
from tests.agent_helpers import FERRIES, SAUNAS, Opening, set_up
from tests.conftest import TEST_SUPABASE_URL, TokenFactory, auth

pytestmark = [pytest.mark.db, pytest.mark.usefixtures("db")]

STORAGE = f"{TEST_SUPABASE_URL}/storage/v1/object"
TABLES = {table.name: table for table in Base.metadata.tables.values()}


@pytest.fixture
def user() -> uuid.UUID:
    return uuid.uuid4()


@pytest.fixture
def token(user: uuid.UUID, make_token: TokenFactory) -> str:
    return make_token(user)


@pytest.fixture
async def ids(app: FastAPI, user: uuid.UUID) -> dict[Opening, int]:
    """Someone who has saved a job, asked the agent and pasted in an ad."""
    ids = await set_up(app, user, FERRIES, SAUNAS)
    async with app.state.sessionmaker() as session:
        run_id = uuid.uuid4()
        application = Application(user_id=user, job_id=ids[FERRIES], stage="saved")
        session.add_all(
            [
                application,
                AgentRun(
                    id=run_id, chat_id=run_id, user_id=user, goal="Find me a boat",
                    paused={"state": "only for the server"},
                    answer={"text": "One job.", "jobs": [{"job_id": ids[SAUNAS]}]},
                ),
                Job(
                    added_by=user, company_name="Example Oy", title="Harbour Master",
                    url="https://example.com/harbour", canonical_url="https://example.com/harbour",
                    fingerprint=f"pasted:{user}", description_text="Look after the boats.",
                ),
                ModelCall(
                    user_id=user, purpose="run_agent", provider="groq", model="a", status="ok"
                ),
                Task(kind="daily_round", payload={"user_id": str(user)}, idempotency_key="round"),
            ]
        )  # fmt: skip
        await session.flush()
        session.add_all(
            [
                AgentStep(
                    run_id=run_id, position=1, kind="search_jobs", title="Looked for boats",
                    status="done", jobs=[ids[FERRIES]], call_id="call_1",
                ),
                ApplicationText(
                    application_id=application.id, kind="letter", status="draft",
                    body="I like boats.",
                ),
                Interview(
                    application_id=application.id, name="First interview",
                    held_on=date(2027, 1, 14), people=["Petra Salo"],
                ),
                InterviewPrep(application_id=application.id, points=["I like boats."]),
                question := InterviewQuestion(
                    application_id=application.id, position=1, topic="motive",
                    question="Why boats?",
                ),
            ]
        )  # fmt: skip
        await session.flush()
        session.add(InterviewTry(question_id=question.id, asked="Why boats?", answer="They float."))
        await session.commit()
    return ids


@pytest.fixture
async def sign_ins(app: FastAPI, user: uuid.UUID, db: None) -> AsyncIterator[None]:
    """Supabase's own table, with this one person in it."""
    async with app.state.engine.begin() as connection:
        await connection.execute(text("create schema auth"))
        await connection.execute(text("create table auth.users (id uuid primary key)"))
        await connection.execute(text("insert into auth.users values (:id)"), {"id": user})
    yield
    async with app.state.engine.begin() as connection:
        await connection.execute(text("drop schema auth cascade"))


@pytest.fixture
def files() -> Iterator[respx.MockRouter]:
    with respx.mock(assert_all_called=False) as router:
        router.post(f"{STORAGE}/list/cvs", name="list").mock(
            return_value=httpx.Response(200, json=[{"name": "a.pdf"}, {"name": "b.docx"}])
        )
        router.request("DELETE", f"{STORAGE}/cvs", name="delete").mock(
            return_value=httpx.Response(200, json=[{}, {}])
        )
        yield router


async def _count(app: FastAPI, *where: Any) -> int:
    async with app.state.sessionmaker() as session:
        return await session.scalar(select(func.count()).where(*where)) or 0


async def test_the_export_has_everything(
    app: FastAPI, client: httpx.AsyncClient, token: str, ids: dict[Opening, int], user: uuid.UUID
) -> None:
    response = await client.get("/me/export", headers=auth(token))
    assert response.status_code == 200, response.text
    body = response.json()

    # Each table that says whose its rows are.
    owned = {name for name, table in TABLES.items() if any(owner in table.c for owner in OWNERS)}
    expected = {NAMES.get(name, name) for name in owned - NOT_THEIRS}
    assert body.keys() == expected | {"made_at", "jobs"}
    assert str(user) not in response.text

    assert body["profiles"][0]["headline"] and body["profile_skills"]
    assert body["profiles"][0]["stories"] == []
    assert body["jobs_you_added"][0]["description_text"] == "Look after the boats."
    saved = body["applications"][0]
    assert saved["job_id"] == ids[FERRIES]
    assert saved["application_texts"][0]["body"] == "I like boats."
    assert saved["interviews"][0]["people"] == ["Petra Salo"]
    assert saved["interview_preps"][0]["points"] == ["I like boats."]
    assert saved["interview_questions"][0]["interview_tries"][0]["answer"] == "They float."
    run = body["agent_runs"][0]
    assert (run["goal"], run["agent_steps"][0]["title"]) == ("Find me a boat", "Looked for boats")
    # The numbers say which jobs they are, also one that only an answer talks about.
    assert body["jobs"][str(ids[FERRIES])]["title"] == FERRIES.title
    assert body["jobs"][str(ids[SAUNAS])]["title"] == SAUNAS.title

    async with app.state.sessionmaker() as session:
        email_token = await session.scalar(select(Preferences.email_token))
    assert str(email_token) not in response.text and "only for the server" not in response.text


async def test_no_table_is_forgotten() -> None:
    """Whoever adds a table about people finds out here when the export can't tell whose it is."""
    for name, table in TABLES.items():
        about = {key.column.table.name for key in table.foreign_keys}
        if "profiles" in about:
            assert any(owner in table.c for owner in OWNERS), name
        elif about & {"applications", "agent_runs", "documents", *INSIDE}:
            assert name in INSIDE, name
    for name, columns in LEFT_OUT.items():
        assert columns <= set(TABLES[name].c.keys()), name


@pytest.mark.usefixtures("sign_ins")
async def test_deleting_leaves_nothing(
    app: FastAPI,
    client: httpx.AsyncClient,
    make_token: TokenFactory,
    token: str,
    ids: dict[Opening, int],
    user: uuid.UUID,
    files: respx.MockRouter,
) -> None:
    other = uuid.uuid4()
    async with app.state.sessionmaker() as session:
        await session.execute(text("insert into auth.users values (:id)"), {"id": other})
        await session.commit()
    assert (await client.get("/me", headers=auth(make_token(other)))).status_code == 200

    response = await client.delete("/me", headers=auth(token))
    assert response.status_code == 204, response.text

    # Storage gets their own token, and their whole folder is emptied.
    asked = files["delete"].calls.last.request
    assert json.loads(asked.content) == {"prefixes": [f"{user}/a.pdf", f"{user}/b.docx"]}
    assert asked.headers["Authorization"] == f"Bearer {token}"
    for name, table in TABLES.items():
        for owner in OWNERS:
            if owner in table.c:
                assert await _count(app, table.c[owner] == user) == 0, name
    assert await _count(app, AgentStep.title == "Looked for boats") == 0
    assert await _count(app, Task.payload["user_id"].astext == str(user)) == 0
    # The jobs from the boards are everybody's, and so is the count of calls to models.
    assert await _count(app, Job.id.in_(ids.values())) == len(ids)
    assert await _count(app, ModelCall.user_id.is_(None)) == 1
    async with app.state.sessionmaker() as session:
        assert (await session.scalars(text("select id from auth.users"))).all() == [other]
    assert await _count(app, Profile.user_id == other) == 1

    # Another tab still has a token that's good for a while.
    late = await client.get("/me", headers=auth(token))
    assert (late.status_code, late.json()["error"]["code"]) == (401, "account_deleted")
    assert await _count(app, Profile.user_id == user) == 0
    said = {"key": "tidy"}
    late = await client.put("/applications/nudges/not-now", headers=auth(token), json=said)
    assert (late.status_code, late.json()["error"]["code"]) == (401, "account_deleted")


@pytest.mark.usefixtures("sign_ins", "ids")
@pytest.mark.parametrize("broken", ["list", "delete"])
async def test_nothing_goes_while_storage_is_down(
    app: FastAPI,
    client: httpx.AsyncClient,
    token: str,
    user: uuid.UUID,
    files: respx.MockRouter,
    broken: str,
) -> None:
    files[broken].mock(return_value=httpx.Response(500, text="no"))
    response = await client.delete("/me", headers=auth(token))
    assert response.status_code == 502
    assert "your account is still here" in response.json()["error"]["message"]
    assert (await client.get("/me", headers=auth(token))).status_code == 200
    assert await _count(app, Application.user_id == user) == 1


async def test_a_big_folder_is_emptied_page_by_page(
    client: httpx.AsyncClient, token: str, user: uuid.UUID, files: respx.MockRouter
) -> None:
    pages = [[{"name": f"{number}.pdf"} for number in range(100)], [{"name": "last.pdf"}]]
    files["list"].side_effect = [httpx.Response(200, json=page) for page in pages]
    assert (await client.delete("/me", headers=auth(token))).status_code == 204
    gone = [json.loads(call.request.content)["prefixes"] for call in files["delete"].calls]
    assert [len(names) for names in gone] == [100, 1] and gone[1] == [f"{user}/last.pdf"]
