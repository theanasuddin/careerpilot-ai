"""What models do for the demo ahead of time: runs of the agent to play back, and matches in
words."""

import uuid
from collections.abc import Callable, Iterator
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from functools import partial
from typing import Any

import httpx
import pytest
import respx
from agents.testing import ScriptedModel
from fastapi import FastAPI
from sqlalchemy import func, select, update

from careerpilot.agent import run, runs
from careerpilot.agent.desk import Desk
from careerpilot.agent.run import pursue
from careerpilot.api import demo as route
from careerpilot.core.config import Settings
from careerpilot.core.limits import Limiter
from careerpilot.db.models import (
    AgentRun,
    AgentStep,
    Application,
    DemoRun,
    DemoVisitor,
    Job,
    MatchExplanation,
    Profile,
    Task,
)
from careerpilot.demo import DEMO_PERSON, ahead, reel
from careerpilot.demo.ahead import Turn, begin, take_turn
from careerpilot.demo.reel import GOALS, Goal, NotKept, goals_on_show, goals_to_record, record
from careerpilot.demo.stage import ZONE, set_the_stage
from careerpilot.demo.story import BOARD
from careerpilot.llm.router import NoModelAvailable
from careerpilot.matching import explain
from tests.agent_helpers import FERRIES, PIPELINES, SAUNAS, Opening, add_openings, calls, says
from tests.conftest import auth
from tests.cv_helpers import GROQ, model_reply
from tests.letter_helpers import Letters as Browser
from tests.letter_helpers import code

pytestmark = [pytest.mark.db, pytest.mark.usefixtures("db")]

SHORTLIST, FOLLOW_UP, LEARN = GOALS
MARINA = Opening("Python Developer", ("Python", "PostgreSQL"), "Helsinki, Finland", "marina")
# What the agent says about the two that she hasn't saved.
NOTES = {SAUNAS: "You know Python and Docker.", PIPELINES: "You wrote your thesis on data."}


@pytest.fixture
async def ids(app: FastAPI, monkeypatch: pytest.MonkeyPatch) -> dict[Opening, int]:
    """Four real jobs. Mira has saved two of them, so the other two are news to her."""
    monkeypatch.setattr(route, "_copies", Limiter(100, 60))
    async with app.state.sessionmaker() as session:
        ids = await add_openings(session, FERRIES, SAUNAS, MARINA, PIPELINES)
        await set_the_stage(session, datetime.now(ZONE).date())
        await session.commit()
        saved = select(Application.job_id).where(Application.user_id == DEMO_PERSON)
        left = set(ids.values()) - set(await session.scalars(saved))
    assert left == {ids[opening] for opening in NOTES}
    return ids


type Script = Callable[..., ScriptedModel]


@pytest.fixture
def script(monkeypatch: pytest.MonkeyPatch) -> Iterator[Script]:
    def follow(*steps: Any) -> ScriptedModel:
        model = ScriptedModel(steps)
        monkeypatch.setattr(run, "pursue", partial(pursue, model=model))
        return model

    with respx.mock(assert_all_called=False) as net:
        reply = model_reply({"about_work": True, "wants": []})
        net.post(GROQ).mock(return_value=reply)
        yield follow


def saves(ids: dict[Opening, int]) -> tuple[Any, ...]:
    """A run that finds two jobs, saves them and says so."""
    jobs = [{"id": ids[opening], "note": note} for opening, note in NOTES.items()]
    named = "\n".join(f"#{job['id']}: {job['note']}" for job in jobs)
    return (
        calls("search_jobs", "c1", work="backend", places=["Tampere"], without_finnish=True),
        calls("read_jobs", "c2", ids=[job["id"] for job in jobs]),
        calls("save_jobs", "c3", jobs=jobs),
        says(f"Both are on your board now.\n{named}"),
    )


async def record_it(app: FastAPI, goal: Goal = SHORTLIST) -> None:
    await record(app.state.sessionmaker, app.state.settings, goal)


async def visit(client: httpx.AsyncClient) -> Browser:
    response = await client.post("/demo")
    assert response.status_code == 200, response.text
    return Browser(client, auth(response.json()["token"]))


async def saved_by_agent(browser: Browser) -> dict[int, str]:
    items = (await browser.done("GET", "/applications"))["items"]
    return {
        item["job"]["id"]: item["reason"]
        for item in items
        if item["reason"] and not item["job"]["made_up"]
    }


async def count(app: FastAPI, table: Any, *where: Any) -> int:
    async with app.state.sessionmaker() as session:
        return await session.scalar(select(func.count()).select_from(table).where(*where)) or 0


# Recording


async def test_a_run_is_kept(app: FastAPI, ids: dict[Opening, int], script: Script) -> None:
    script(*saves(ids))
    await record_it(app)

    async with app.state.sessionmaker() as session:
        kept = (await session.scalars(select(DemoRun))).one()
        assert kept.goal == SHORTLIST.text and kept.answer["text"] == "Both are on your board now."
        shown = [(frame["step"]["kind"], frame["step"]["status"]) for frame in kept.frames]
        assert shown == [
            ("search_jobs", "working"), ("search_jobs", "done"),
            ("read_jobs", "working"), ("read_jobs", "done"),
            ("save_jobs", "waiting"), ("save_jobs", "working"), ("save_jobs", "done"),
        ]  # fmt: skip
        assert {goal.text for goal in await goals_to_record(session)} == {
            FOLLOW_UP.text,
            LEARN.text,
        }
        assert await goals_on_show(session) == [SHORTLIST.text]
    # It worked on a copy. Mira's own board has only what the story put there.
    assert await count(app, Application, Application.user_id == DEMO_PERSON) == len(BOARD) + 2
    assert await count(app, Profile) == 1 and await count(app, DemoVisitor) == 0


async def test_waits_for_a_model_are_left_out(
    app: FastAPI,
    client: httpx.AsyncClient,
    ids: dict[Opening, int],
    script: Script,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    script(*saves(ids))
    scripted = run.pursue

    async def busy(desk: Desk, goal: str, **values: Any) -> run.Outcome:
        """Before the first step, and again after the yes."""
        async with desk.steps.working("wait", "Waiting 40 seconds", "Waited") as wait:
            pass
        wait.milliseconds = 40_000
        return await scripted(desk, goal, **values)

    monkeypatch.setattr(run, "pursue", busy)
    await record_it(app)
    async with app.state.sessionmaker() as session:
        kept = (await session.scalars(select(DemoRun))).one()
        shown = [(frame["step"]["position"], frame["step"]["kind"]) for frame in kept.frames]
        assert shown == [
            (1, "search_jobs"), (1, "search_jobs"), (2, "read_jobs"), (2, "read_jobs"),
            (3, "save_jobs"), (3, "save_jobs"), (3, "save_jobs"),
        ]  # fmt: skip
        assert kept.milliseconds < 0

    mira = await visit(client)
    waiting = (await mira.states("/agent/runs", goal=SHORTLIST.text))[-1]
    path = f"/agent/runs/{waiting['id']}/reply"
    done = (await mira.states(path, step=3, approved=True))[-1]
    assert (done["status"], len(done["steps"])) == ("done", 3)
    assert len(await saved_by_agent(mira)) == 2


async def test_a_run_that_is_not_fit_to_be_shown(
    app: FastAPI, ids: dict[Opening, int], script: Script
) -> None:
    later = datetime.now(UTC) + timedelta(hours=2)
    script(NoModelAvailable(configured=True, retry_at=later))
    with pytest.raises(NotKept) as busy:
        await record_it(app)
    assert busy.value.retry_at == later

    script(calls("change_preferences", "c1", what="places", add=["Berlin"]), says("Done."))
    with pytest.raises(NotKept, match="changed something"):
        await record_it(app)
    # Visitors should see that it asks first.
    script(says("Here are five for you."))
    with pytest.raises(NotKept, match="saved nothing"):
        await record_it(app)
    script(RuntimeError("The cable came loose"))
    with pytest.raises(RuntimeError):
        await record_it(app)
    assert await count(app, DemoRun) == 0
    # The copies are gone, whatever happened.
    assert await count(app, Profile) == 1


async def test_when_a_recording_is_out_of_date(
    app: FastAPI, ids: dict[Opening, int], script: Script
) -> None:
    for goal in GOALS:
        script(*(saves(ids) if goal is SHORTLIST else [says("Nothing for now.")]))
        await record_it(app, goal)
    now = datetime.now(UTC)
    async with app.state.sessionmaker() as session:

        async def due(at: datetime = now) -> list[Goal]:
            session.expire_all()
            return await goals_to_record(session, at)

        assert await due() == []
        # What it says about her board names days, so that one is for a day only.
        assert await due(now + timedelta(days=1)) == [FOLLOW_UP]
        assert await due(now + timedelta(days=8)) == list(GOALS)
        assert await goals_on_show(session, now + timedelta(days=1)) == [
            goal.text for goal in GOALS
        ]
        assert await goals_on_show(session, now + timedelta(days=3)) == [
            SHORTLIST.text,
            LEARN.text,
        ]
        await session.execute(update(Job).where(Job.id == ids[SAUNAS]).values(closed_at=func.now()))
        assert await due() == [SHORTLIST]
        await session.execute(update(DemoRun).values(story="another"))
        assert await due() == list(GOALS)


# Playing back


async def test_watching_a_recording(
    app: FastAPI, client: httpx.AsyncClient, ids: dict[Opening, int], script: Script
) -> None:
    script(*saves(ids))
    await record_it(app)
    mira, other = await visit(client), await visit(client)
    home = await mira.done("GET", "/agent")
    assert (home["suggestions"], home["chats"]) == ([SHORTLIST.text], [])

    states = await mira.states("/agent/runs", goal=SHORTLIST.text)
    first, waiting = states[0], states[-1]
    assert (first["status"], first["steps"]) == ("working", [])
    assert [step["kind"] for step in waiting["steps"]] == ["search_jobs", "read_jobs", "save_jobs"]
    assert (waiting["status"], waiting["answer"]) == ("waiting", None)
    proposal = waiting["steps"][-1]["proposal"]
    assert [(job["job"]["id"], job["note"]) for job in proposal["jobs"]] == [
        (ids[opening], note) for opening, note in NOTES.items()
    ]
    assert not await saved_by_agent(mira)

    path = f"/agent/runs/{waiting['id']}/reply"
    done = (await mira.states(path, step=3, approved=True))[-1]
    assert (done["status"], done["answer"]["text"]) == ("done", "Both are on your board now.")
    assert (done["steps"][-1]["title"], done["steps"][-1]["proposal"]) == ("Saved 2 jobs", None)
    # Each leads to its place on the board, as if the agent had just put it there.
    assert all(job["application_id"] for job in done["steps"][-1]["jobs"])
    assert await saved_by_agent(mira) == {ids[job]: note for job, note in NOTES.items()}
    assert not await saved_by_agent(other)
    # A look at the chat later says the same.
    assert (await mira.done("GET", f"/agent/chats/{done['chat_id']}"))["runs"] == [done]
    # Asking for it again is fine: they're on the board already.
    again = (await mira.states("/agent/runs", goal=SHORTLIST.text))[-1]
    path = f"/agent/runs/{again['id']}/reply"
    assert (await mira.states(path, step=3, approved=True))[-1]["status"] == "done"
    assert len(await saved_by_agent(mira)) == 2
    # A question about the answer would need a model.
    more = await mira.ask("POST", "/agent/runs", goal=SHORTLIST.text, chat_id=done["chat_id"])
    assert code(more) == (403, "demo")


async def test_saying_no_or_only_one_of_them(
    app: FastAPI, client: httpx.AsyncClient, ids: dict[Opening, int], script: Script
) -> None:
    script(*saves(ids))
    await record_it(app)
    mira = await visit(client)

    waiting = (await mira.states("/agent/runs", goal=SHORTLIST.text))[-1]
    path = f"/agent/runs/{waiting['id']}/reply"
    done = (await mira.states(path, step=3, approved=False, comment="Not now"))[-1]
    step = done["steps"][-1]
    assert (done["status"], step["status"], step["comment"]) == ("done", "declined", "Not now")
    assert done["answer"]["text"].startswith("I've left your board as it is.")
    assert not await saved_by_agent(mira)

    waiting = (await mira.states("/agent/runs", goal=SHORTLIST.text))[-1]
    path = f"/agent/runs/{waiting['id']}/reply"
    done = (await mira.states(path, step=3, approved=True, jobs=[ids[SAUNAS]]))[-1]
    assert done["answer"]["text"].startswith("I've saved 1 of the 2")
    assert [job["job"]["id"] for job in done["answer"]["jobs"]] == [ids[SAUNAS]]
    assert (done["steps"][-1]["title"], done["steps"][-1]["status"]) == ("Saved 1 job", "done")
    assert await saved_by_agent(mira) == {ids[SAUNAS]: NOTES[SAUNAS]}


async def test_stopping_a_recording(
    app: FastAPI, client: httpx.AsyncClient, ids: dict[Opening, int], script: Script
) -> None:
    script(*saves(ids))
    await record_it(app)
    await visit(client)
    sessions = app.state.sessionmaker
    async with sessions() as session:
        visitor = await session.scalar(select(DemoVisitor.user_id))
        run_id = await runs.begin(session, visitor, SHORTLIST.text)
        await runs.ask_to_stop(session, visitor, run_id)
    async with reel.replay(sessions, run_id) as live:
        async for _ in live.changes():
            pass
    async with sessions() as session:
        stopped = await session.get_one(AgentRun, run_id)
        assert (stopped.status, stopped.answer) == ("stopped", None)
        assert await count(app, AgentStep, AgentStep.run_id == run_id) == 0


def test_nobody_waits_for_long() -> None:
    def frames(*after: int) -> list[reel.Frame]:
        return [{"after": each, "step": {}} for each in after]

    assert reel._speed(frames(100, 900)) == 1  # pyright: ignore[reportPrivateUsage]
    # A model that took a minute counts as a short pause, and many of those are squeezed.
    assert reel._speed(frames(60_000)) == 1  # pyright: ignore[reportPrivateUsage]
    assert reel._speed(frames(*[60_000] * 20)) == 0.5  # pyright: ignore[reportPrivateUsage]
    assert reel._speed([]) == 1  # pyright: ignore[reportPrivateUsage]


# One thing at a time


async def turns(app: FastAPI) -> list[Task]:
    async with app.state.sessionmaker() as session:
        found = await session.scalars(
            select(Task).where(Task.kind == ahead.DEMO_AHEAD).order_by(Task.id)
        )
        return list(found)


async def test_first_the_runs_and_then_the_words(
    app: FastAPI, settings: Settings, ids: dict[Opening, int], monkeypatch: pytest.MonkeyPatch
) -> None:
    done: list[Any] = []

    async def recorded(_sessions: Any, _settings: Any, goal: Goal) -> None:
        done.append(goal)
        async with app.state.sessionmaker() as session:
            answer = {
                "text": "Look.",
                "jobs": [{"job_id": ids[PIPELINES], "text": "", "by_model": True}],
            }
            session.add(DemoRun(goal=goal.text, frames=[], answer=answer, story=reel.VERSION))
            await session.commit()

    async def explained(
        session: Any, _settings: Any, user_id: uuid.UUID, job_id: int, _person: Any, sources: Any
    ) -> None:
        if job_id == ids[MARINA]:
            raise explain.NothingToSay
        done.append(job_id)
        words = {"source": sources.hash, "points": [], "made_by": "A model"}
        session.add(MatchExplanation(user_id=user_id, job_id=job_id, **words))
        await session.commit()

    async def letter_recorded(*_: Any) -> None:
        done.append("the letter")

    async def letter_is_due(*_: Any) -> bool:
        return "the letter" not in done

    monkeypatch.setattr(ahead, "record", recorded)
    monkeypatch.setattr(ahead, "record_letter", letter_recorded)
    monkeypatch.setattr(ahead, "is_due", letter_is_due)
    monkeypatch.setattr(explain, "explain", explained)
    async with app.state.sessionmaker() as session:
        await begin(session)
        await begin(session)
        await session.commit()
    [first] = await turns(app)
    turn = Turn.of(first.payload)
    assert turn == Turn(datetime.now(ZONE).date().isoformat())
    for _ in range(30):
        before = len(await turns(app))
        await take_turn(app.state.sessionmaker, settings, turn)
        found = await turns(app)
        if len(found) == before:
            break
        turn = Turn.of(found[-1].payload)
    # Everything is done, and the one that no model had words for wasn't tried twice.
    assert set(done[:4]) == {"the letter", *GOALS}
    on_board = set(done[4:])
    assert len(done[4:]) == len(on_board) and ids[PIPELINES] in on_board
    assert turn.skip == [ids[MARINA]] and turn.runs == 4
    assert ids[FERRIES] in on_board and ids[SAUNAS] in on_board
    # The ads that are gone count too, because someone may open their page.
    assert len(on_board) == len(BOARD) + 3


async def test_when_every_model_is_busy(
    app: FastAPI, settings: Settings, ids: dict[Opening, int], monkeypatch: pytest.MonkeyPatch
) -> None:
    now = datetime.now(UTC)
    problem: Exception = NotKept("It ended early (models_busy).", now + timedelta(hours=3))

    async def fails(*_: Any, **__: Any) -> None:
        raise problem

    monkeypatch.setattr(ahead, "record", fails)
    monkeypatch.setattr(ahead, "record_letter", fails)
    monkeypatch.setattr(explain, "explain", fails)
    today = Turn(datetime.now(ZONE).date().isoformat())

    async def after(turn: Turn) -> tuple[Turn, timedelta]:
        await take_turn(app.state.sessionmaker, settings, turn)
        task = (await turns(app))[-1]
        return Turn.of(task.payload), task.run_after - now

    # The next try is when there's a model again, and it won't be the same goal.
    turn, wait = await after(today)
    assert (turn.number, turn.runs, wait) == (1, 1, timedelta(hours=3))
    problem = NotKept("It changed something.")
    turn, wait = await after(turn)
    assert turn.runs == 2 and wait < timedelta(minutes=4)
    # After eight of them it goes on with the words.
    problem = NoModelAvailable(configured=True, retry_at=None)
    turn, wait = await after(replace(turn, number=9, runs=8))
    assert (turn.number, turn.runs) == (10, 8) and wait > timedelta(minutes=29)

    # Neither yesterday's turn nor another story's goes on, and there's an end to it.
    before = len(await turns(app))
    await take_turn(app.state.sessionmaker, settings, replace(turn, day="2026-01-01"))
    await take_turn(app.state.sessionmaker, settings, replace(turn, story="the one before"))
    await take_turn(app.state.sessionmaker, settings, replace(turn, number=ahead.MOST_THINGS))
    assert len(await turns(app)) == before
