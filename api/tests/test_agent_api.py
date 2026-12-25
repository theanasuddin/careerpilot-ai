"""Runs in the API: starting, watching, answering, stopping, and what's kept of them."""

import asyncio
import json
import uuid
from collections.abc import AsyncIterator, Callable, Iterator
from datetime import UTC, datetime, timedelta
from functools import partial
from typing import Any

import httpx
import pytest
import respx
from agents.testing import ScriptedModel
from fastapi import FastAPI
from sqlalchemy import func, select, update

from landswell.agent import run
from landswell.agent.run import pursue
from landswell.db.models import (
    AgentRun,
    AgentStep,
    Application,
    DailyUsage,
    InternalSetting,
    Interview,
    Preferences,
    Profile,
)
from landswell.llm.router import NoModelAvailable
from tests.agent_helpers import FERRIES, SAUNAS, Opening, calls, says, set_up
from tests.conftest import TokenFactory, auth
from tests.cv_helpers import GROQ, model_reply

pytestmark = [pytest.mark.db, pytest.mark.usefixtures("db")]

GOAL = "Find backend jobs in Tampere"
SEARCH = {"work": "backend", "places": ["Tampere"], "without_finnish": True}


@pytest.fixture
def user_id() -> uuid.UUID:
    return uuid.uuid4()


@pytest.fixture
def headers(make_token: TokenFactory, user_id: uuid.UUID) -> dict[str, str]:
    return auth(make_token(user_id=user_id))


@pytest.fixture
async def ids(app: FastAPI, user_id: uuid.UUID) -> dict[Opening, int]:
    return await set_up(app, user_id)


type Script = Callable[..., ScriptedModel]


@pytest.fixture
def script(monkeypatch: pytest.MonkeyPatch) -> Iterator[Script]:
    """What the model says in the next runs. The small one that checks goals agrees to all."""

    def follow(*steps: Any) -> ScriptedModel:
        model = ScriptedModel(steps)
        monkeypatch.setattr(run, "pursue", partial(pursue, model=model))
        return model

    with respx.mock:
        reply = model_reply({"about_work": True, "wants": []})
        respx.post(GROQ).mock(return_value=reply)
        yield follow


class Agent:
    """The agent as a signed-in person's browser sees it."""

    def __init__(self, client: httpx.AsyncClient, headers: dict[str, str]) -> None:
        self._client, self._headers = client, headers

    async def ask(self, method: str, path: str, **json_body: Any) -> httpx.Response:
        return await self._client.request(
            method, path, headers=self._headers, json=json_body or None
        )

    async def get(self, path: str) -> Any:
        response = await self.ask("GET", path)
        assert response.status_code == 200, response.text
        return response.json()

    async def states(self, path: str, **body: Any) -> list[dict[str, Any]]:
        """Every state that a stream sent."""
        response = await self.ask("POST", path, **body)
        assert response.status_code == 200, response.text
        assert response.headers["content-type"].startswith("text/event-stream")
        return [
            json.loads(line.removeprefix("data: "))
            for line in response.text.splitlines()
            if line.startswith("data: ")
        ]

    async def give(self, goal: str = GOAL, **body: Any) -> dict[str, Any]:
        """The last state of a new run."""
        return (await self.states("/agent/runs", goal=goal, **body))[-1]


@pytest.fixture
async def agent(client: httpx.AsyncClient, headers: dict[str, str]) -> AsyncIterator[Agent]:
    yield Agent(client, headers)


def code(response: httpx.Response) -> tuple[int, str]:
    return response.status_code, response.json()["error"]["code"]


async def test_watching_a_run(
    agent: Agent, app: FastAPI, ids: dict[Opening, int], script: Script
) -> None:
    script(
        calls("search_jobs", "c1", why="Start in Tampere", **SEARCH),
        calls("read_jobs", "c2", ids=[ids[SAUNAS]]),
        says(f"One of them fits.\n#{ids[SAUNAS]}: You know Python."),
    )
    states = await agent.states("/agent/runs", goal=f"  {GOAL} ")

    first, last = states[0], states[-1]
    assert (first["goal"], first["status"], first["steps"]) == (GOAL, "working", [])
    assert first["chat_id"] == first["id"]
    # It never goes back, and never shows two things at once as being done.
    counts = [len(state["steps"]) for state in states]
    assert counts == sorted(counts)
    assert (last["status"], last["answer"]["text"]) == ("done", "One of them fits.")
    [noted] = last["answer"]["jobs"]
    assert (noted["job"]["id"], noted["note"]) == (ids[SAUNAS], "You know Python.")
    assert noted["job"]["match"]["score"] == 75
    search, read = last["steps"]
    assert search["title"] == "Looked for backend jobs in Tampere that don't need Finnish"
    assert (search["why"], search["status"]) == ("Start in Tampere", "done")
    assert search["found"] == "3 jobs, 1 strong and 2 possible. 2 in Tampere, 1 remote"
    assert search["jobs"][0] == {
        "id": ids[SAUNAS], "title": "Backend Engineer", "company": "Borealis",
        "application_id": None,
    }  # fmt: skip
    assert (read["kind"], read["proposal"]) == ("read_jobs", None)
    # Whoever opens the chat later sees the same.
    chat = await agent.get(f"/agent/chats/{last['chat_id']}")
    assert chat["runs"] == [last]
    assert last["finished_at"] is not None

    home = await agent.get("/agent")
    assert (home["runs_left"], home["runs_a_day"]) == (9, 10)
    [mine] = home["chats"]
    assert (mine["goal"], mine["status"], mine["questions"]) == (GOAL, "done", 1)


async def test_a_question_in_the_same_chat(
    agent: Agent, ids: dict[Opening, int], script: Script
) -> None:
    script(
        calls("search_jobs", "c1", **SEARCH),
        calls("read_jobs", "c2", ids=[ids[SAUNAS]]),
        says(f"One of them fits.\n#{ids[SAUNAS]}: You know Python."),
    )
    first = await agent.give()
    # It may name a job from the answer before without looking for it again.
    model = script(says(f"Because it's remote.\n#{ids[SAUNAS]}: You know Docker."))
    second = await agent.give("Why that one?", chat_id=first["chat_id"])

    assert second["chat_id"] == first["chat_id"] and second["id"] != first["id"]
    assert second["answer"]["jobs"][0]["note"] == "You know Docker."
    assert model.first_call is not None
    before = model.first_call.input[1]
    assert before["content"] == (  # type: ignore[index]
        f"One of them fits.\n#{ids[SAUNAS]} Backend Engineer at Borealis: You know Python."
    )
    [chat] = (await agent.get("/agent"))["chats"]
    assert (chat["goal"], chat["questions"]) == (GOAL, 2)
    assert len((await agent.get(f"/agent/chats/{chat['id']}"))["runs"]) == 2


async def test_a_question_about_what_it_did(
    agent: Agent, ids: dict[Opening, int], script: Script
) -> None:
    """The answer doesn't list the job, so the next run hears which one it was."""
    updates = [{"id": ids[SAUNAS], "stage": "applied"}]
    script(calls("update_application", "c1", updates=updates), says("Good luck with it."))
    waiting = await agent.give("I applied to Borealis")
    states = await agent.states(f"/agent/runs/{waiting['id']}/reply", step=1, approved=True)
    assert states[-1]["answer"] == {"text": "Good luck with it.", "jobs": []}

    model = script(says("That was today."))
    await agent.give("When was that?", chat_id=waiting["chat_id"])
    assert model.first_call is not None
    assert model.first_call.input[1]["content"] == (  # type: ignore[index]
        f"Good luck with it.\n#{ids[SAUNAS]} Backend Engineer at Borealis"
    )


async def test_yes_to_some_of_the_jobs(
    agent: Agent, app: FastAPI, user_id: uuid.UUID, ids: dict[Opening, int], script: Script
) -> None:
    wanted = [
        {"id": ids[SAUNAS], "note": "You built pipelines in Python."},
        {"id": ids[FERRIES], "note": "You know Docker."},
    ]
    script(
        calls("search_jobs", "c0", **SEARCH),
        calls("read_jobs", "c1", ids=[job["id"] for job in wanted]),
        calls("save_jobs", "c2", jobs=wanted),
        says("I saved one of them."),
    )
    waiting = await agent.give()

    assert (waiting["status"], waiting["answer"]) == ("waiting", None)
    step = waiting["steps"][-1]
    assert (step["status"], step["title"]) == ("waiting", "Save 2 jobs")
    assert [(job["job"]["id"], job["note"]) for job in step["proposal"]["jobs"]] == [
        (job["id"], job["note"]) for job in wanted
    ]
    path = f"/agent/runs/{waiting['id']}/reply"
    # While it waits, the chat takes no other question, but a new chat is fine.
    refused = await agent.ask("POST", "/agent/runs", goal=GOAL, chat_id=waiting["chat_id"])
    assert code(refused) == (409, "waits_for_answer")
    assert code(await agent.ask("POST", path, step=1, approved=True)) == (409, "nothing_to_answer")

    states = await agent.states(path, step=3, approved=True, jobs=[ids[SAUNAS]])

    assert [state["status"] for state in states][-1] == "done"
    done = states[-1]["steps"][-1]
    assert (done["title"], done["status"], done["proposal"]) == ("Saved 1 job", "done", None)
    async with app.state.sessionmaker() as session:
        [row] = (
            await session.scalars(select(Application).where(Application.user_id == user_id))
        ).all()
        assert (row.job_id, row.reason) == (ids[SAUNAS], "You built pipelines in Python.")
        assert row.run_id == uuid.UUID(waiting["id"])
        # It's on their board now, and the step leads there.
        assert [job["application_id"] for job in done["jobs"]] == [str(row.id)]
        # What it takes to go on is gone as soon as it isn't needed.
        assert (await session.scalar(select(AgentRun.paused))) is None
    # Answering twice changes nothing.
    again = await agent.ask("POST", path, step=3, approved=False)
    assert code(again) == (409, "nothing_to_answer")
    # A run with a question in the middle is still one run.
    assert (await agent.get("/agent"))["runs_left"] == 9


async def test_no_with_a_word_why(agent: Agent, ids: dict[Opening, int], script: Script) -> None:
    script(
        calls("change_preferences", "c1", what="places", add=["Berlin"]),
        says("I left your places as they were."),
    )
    waiting = await agent.give("Look in Berlin too")
    assert waiting["steps"][0]["proposal"]["changes"] == ["Add Berlin to your places"]

    path = f"/agent/runs/{waiting['id']}/reply"
    done = (await agent.states(path, step=1, approved=False, comment="Not now"))[-1]

    assert (done["steps"][0]["status"], done["steps"][0]["comment"]) == ("declined", "Not now")
    assert done["answer"]["text"] == "I left your places as they were."
    assert (await agent.get("/me"))["preferences"]["locations"] == ["Helsinki"]


async def test_when_the_models_are_busy_the_run_does_not_count(
    agent: Agent, ids: dict[Opening, int], script: Script
) -> None:
    later = datetime.now(UTC) + timedelta(hours=1)
    script(NoModelAvailable(configured=True, retry_at=later))
    state = await agent.give()

    assert (state["status"], state["cut_short"]) == ("done", "models_busy")
    assert datetime.fromisoformat(state["retry_at"]) == later
    assert (await agent.get("/agent"))["runs_left"] == 10


async def test_a_run_that_breaks(agent: Agent, ids: dict[Opening, int], script: Script) -> None:
    script(calls("search_jobs", "c1", **SEARCH), RuntimeError("The cable came loose"))
    state = await agent.give()

    assert (state["status"], state["answer"]) == ("failed", None)
    # The steps up to there are still worth a look.
    assert [step["status"] for step in state["steps"]] == ["done"]
    # And the next goal can start right away.
    script(says("None of them fit."))
    assert (await agent.give())["status"] == "done"


async def test_ten_goals_a_day(
    agent: Agent, app: FastAPI, user_id: uuid.UUID, ids: dict[Opening, int], script: Script
) -> None:
    async with app.state.sessionmaker() as session:
        day = datetime.now(UTC).date()
        session.add(DailyUsage(user_id=user_id, action="run_agent", day=day, used=10))
        await session.commit()
    assert (await agent.get("/agent"))["runs_left"] == 0
    refused = await agent.ask("POST", "/agent/runs", goal=GOAL)
    assert code(refused) == (429, "daily_limit")
    assert not (await agent.get("/agent"))["chats"]


async def add_run(app: FastAPI, user_id: uuid.UUID, minutes_ago: float = 0, **fields: Any) -> str:
    """A run that another server works on, or worked on."""
    run_id = uuid.uuid4()
    then = datetime.now(UTC) - timedelta(minutes=minutes_ago)
    async with app.state.sessionmaker() as session:
        session.add(AgentRun(id=run_id, user_id=user_id, chat_id=run_id, goal=GOAL, **fields))
        await session.flush()
        session.add(
            AgentStep(
                run_id=run_id, position=1, kind="search_jobs", title="Looking", status="working"
            )
        )
        await session.flush()
        await session.execute(
            update(AgentRun).where(AgentRun.id == run_id).values(updated_at=then, created_at=then)
        )
        await session.commit()
    return str(run_id)


async def test_one_goal_at_a_time(
    agent: Agent, app: FastAPI, user_id: uuid.UUID, ids: dict[Opening, int], script: Script
) -> None:
    run_id = await add_run(app, user_id)

    assert code(await agent.ask("POST", "/agent/runs", goal=GOAL)) == (409, "still_working")
    assert code(await agent.ask("DELETE", f"/agent/chats/{run_id}")) == (409, "still_working")

    stopping = await agent.ask("POST", f"/agent/runs/{run_id}/stop")
    assert (stopping.json()["status"], stopping.json()["stopping"]) == ("working", True)


async def test_a_run_whose_server_went_away(
    agent: Agent, app: FastAPI, user_id: uuid.UUID, ids: dict[Opening, int], script: Script
) -> None:
    run_id = await add_run(app, user_id, minutes_ago=4)

    [state] = (await agent.get(f"/agent/chats/{run_id}"))["runs"]
    assert (state["status"], state["steps"][0]["status"]) == ("failed", "failed")
    script(says("None of them fit."))
    assert (await agent.give())["status"] == "done"
    assert (await agent.ask("DELETE", f"/agent/chats/{run_id}")).status_code == 204


async def test_stopping_a_run_that_waits(
    agent: Agent, ids: dict[Opening, int], script: Script
) -> None:
    script(calls("change_preferences", "c1", what="places", add=["Berlin"]))
    waiting = await agent.give("Look in Berlin too")
    stopped = await agent.ask("POST", f"/agent/runs/{waiting['id']}/stop")

    assert stopped.status_code == 200
    state = stopped.json()
    assert (state["status"], state["steps"][0]["status"]) == ("stopped", "declined")
    path = f"/agent/runs/{waiting['id']}/reply"
    assert code(await agent.ask("POST", path, step=1, approved=True)) == (409, "nothing_to_answer")


async def test_two_clicks_start_one_run(
    agent: Agent, ids: dict[Opening, int], script: Script
) -> None:
    script(says("None of them fit."), says("None of them fit."))
    answers = await asyncio.gather(*(agent.ask("POST", "/agent/runs", goal=GOAL) for _ in range(2)))
    assert sorted(answer.status_code for answer in answers) == [200, 409]


async def test_closing_the_page_does_not_stop_it(
    app: FastAPI, user_id: uuid.UUID, ids: dict[Opening, int], script: Script
) -> None:
    """The stream breaks off after the first state, and the run still gets to its answer."""
    from landswell.agent import runs

    script(calls("search_jobs", "c1", **SEARCH), says("None of them fit."))
    async with app.state.sessionmaker() as session:
        run_id = await runs.begin(session, user_id, GOAL)
    async with runs.live_run(app.state.sessionmaker, app.state.settings, run_id) as live:
        async for _ in live.changes():
            break
    async with app.state.sessionmaker() as session:
        found = await session.get_one(AgentRun, run_id)
        assert (found.status, found.answer["text"]) == ("done", "None of them fit.")


async def test_other_peoples_chats(
    agent: Agent, app: FastAPI, client: httpx.AsyncClient, make_token: TokenFactory,
    ids: dict[Opening, int], script: Script,
) -> None:  # fmt: skip
    script(calls("change_preferences", "c1", what="places", add=["Berlin"]))
    waiting = await agent.give("Look in Berlin too")
    someone = Agent(client, auth(make_token(user_id=uuid.uuid4())))

    run_path, chat_path = f"/agent/runs/{waiting['id']}", f"/agent/chats/{waiting['chat_id']}"
    assert code(await someone.ask("GET", chat_path)) == (404, "not_found")
    assert code(await someone.ask("POST", f"{run_path}/stop")) == (404, "not_found")
    reply = await someone.ask("POST", f"{run_path}/reply", step=1, approved=True)
    assert code(reply) == (404, "not_found")
    goal = await someone.ask("POST", "/agent/runs", goal=GOAL, chat_id=waiting["chat_id"])
    assert code(goal) == (404, "not_found")
    assert not (await someone.get("/agent"))["chats"]
    # Deleting what isn't there is fine, and leaves the other person's chat alone.
    assert (await someone.ask("DELETE", chat_path)).status_code == 204
    assert (await agent.get(chat_path))["runs"][0]["status"] == "waiting"
    assert (await client.get("/agent")).status_code == 401


async def test_deleting_a_chat_keeps_the_saved_jobs(
    agent: Agent, app: FastAPI, ids: dict[Opening, int], script: Script
) -> None:
    jobs = [{"id": ids[SAUNAS], "note": "You know Python."}]
    script(
        calls("search_jobs", "c0", **SEARCH),
        calls("read_jobs", "c1", ids=[ids[SAUNAS]]),
        calls("save_jobs", "c2", jobs=jobs),
        says("Saved."),
    )
    waiting = await agent.give()
    await agent.states(f"/agent/runs/{waiting['id']}/reply", step=3, approved=True)

    assert (await agent.ask("DELETE", f"/agent/chats/{waiting['chat_id']}")).status_code == 204
    assert (await agent.ask("GET", f"/agent/chats/{waiting['chat_id']}")).status_code == 404
    async with app.state.sessionmaker() as session:
        assert await session.scalar(select(func.count()).select_from(AgentStep)) == 0
        saved = (await session.scalars(select(Application))).one()
        assert (saved.job_id, saved.run_id) == (ids[SAUNAS], None)


async def test_goals_that_make_no_sense(agent: Agent, ids: dict[Opening, int]) -> None:
    for goal in ("", "  a ", "x" * 1_001):
        assert (await agent.ask("POST", "/agent/runs", goal=goal)).status_code == 422
    assert (await agent.get("/agent"))["runs_left"] == 10


# Goals to begin with


async def test_goals_to_begin_with(
    agent: Agent, app: FastAPI, client: httpx.AsyncClient, make_token: TokenFactory,
    ids: dict[Opening, int], user_id: uuid.UUID,
) -> None:  # fmt: skip
    home = await agent.get("/agent")
    assert home["suggestions"][0] == (
        "Find new data engineer jobs in Helsinki that don't need Finnish and shortlist five"
    )
    assert len(home["suggestions"]) == 4
    # Names keep their capital letters.
    async with app.state.sessionmaker() as session:
        await session.execute(update(Preferences).values(job_titles=["Senior Java Developer"]))
        await session.commit()
    assert (await agent.get("/agent"))["suggestions"][0].startswith(
        "Find new senior Java developer"
    )

    # What's on their board makes for other goals.
    async with app.state.sessionmaker() as session:
        for opening, stage in ((SAUNAS, "saved"), (FERRIES, "applied")):
            session.add(Application(user_id=user_id, job_id=ids[opening], stage=stage))
        await session.commit()
    assert (await agent.get("/agent"))["suggestions"][1:] == [
        "Draft a letter for the best job I've saved",
        "Which of my applications need a follow-up?",
        "What should I learn next to get more strong matches?",
    ]
    # Who has an interview wants to get ready for it.
    async with app.state.sessionmaker() as session:
        at_acme = select(Application.id).where(Application.job_id == ids[FERRIES]).scalar_subquery()
        tomorrow = datetime.now(UTC).date() + timedelta(days=1)
        session.add(Interview(application_id=at_acme, name="Technical", held_on=tomorrow))
        await session.commit()
    [first, second, *_] = (await agent.get("/agent"))["suggestions"]
    assert first == "Help me get ready for my interview at Acme"
    assert second.startswith("Find new senior Java developer")

    # Someone who signed in a minute ago.
    newcomer = Agent(client, auth(make_token(user_id=uuid.uuid4())))
    assert (await newcomer.get("/agent"))["suggestions"] == [
        "Find new software jobs that don't need Finnish and shortlist five",
        "Which skills do software jobs ask for most?",
    ]
    async with app.state.sessionmaker() as session:
        assert await session.scalar(select(func.count()).select_from(Profile)) == 2


# The check with real models, on a made-up person


async def test_checking_the_agent(
    app: FastAPI, client: httpx.AsyncClient, ids: dict[Opening, int], script: Script
) -> None:
    jobs = [{"id": ids[SAUNAS], "note": "You built a booking service in Python and FastAPI."}]
    script(
        calls("search_jobs", "c0", **SEARCH),
        calls("read_jobs", "c1", ids=[ids[SAUNAS]]),
        calls("save_jobs", "c2", jobs=jobs),
        says(f"One fits.\n#{ids[SAUNAS]}: They run a booking service. You know Rust."),
    )
    async with app.state.sessionmaker() as session:
        secret = await session.scalar(
            select(InternalSetting.value).where(InternalSetting.key == "tick_secret")
        )
    assert (await client.post("/internal/check-agent", json={})).status_code == 403
    response = await client.post(
        "/internal/check-agent", json={"goal": None}, headers={"X-Tick-Secret": secret or ""}
    )

    found = response.json()
    assert (response.status_code, found["status"], found["answer"]) == (200, "done", "One fits.")
    assert found["goal"].startswith("Find new backend jobs in Tampere")
    assert found["jobs"][0].endswith("They run a booking service.")
    assert found["dropped"] == [f"#{ids[SAUNAS]} You know Rust."]
    assert [step["title"] for step in found["steps"]] == [
        "Looked for backend jobs in Tampere that don't need Finnish",
        "Read an ad",
        "Saved 1 job",
    ]
    # The made-up person is gone, and so is what they saved.
    async with app.state.sessionmaker() as session:
        assert not (await session.scalars(select(Application))).all()
        assert await session.scalar(select(func.count()).select_from(Profile)) == 1


async def test_checking_the_agent_with_a_board(
    app: FastAPI, client: httpx.AsyncClient, ids: dict[Opening, int], script: Script
) -> None:
    """The made-up person has applied here and there, for goals about that."""
    model = script(calls("list_applications", "c1"), says("You have 2 applications out."))
    async with app.state.sessionmaker() as session:
        secret = await session.scalar(
            select(InternalSetting.value).where(InternalSetting.key == "tick_secret")
        )
    response = await client.post(
        "/internal/check-agent",
        json={"goal": "Which of my applications need a follow-up?", "board": True},
        headers={"X-Tick-Secret": secret or ""},
    )
    found = response.json()
    assert (response.status_code, found["answer"]) == (200, "You have 2 applications out.")
    [step] = found["steps"]
    assert step["title"] == "Looked at your board"
    told = str(model.calls[-1].input)
    assert "applied 19 days ago" in told and "Call Laura about the team, tomorrow" in told
    async with app.state.sessionmaker() as session:
        assert not (await session.scalars(select(Application))).all()
