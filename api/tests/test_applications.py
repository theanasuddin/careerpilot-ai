"""The board: moving jobs from saved to closed, with dates, notes and a history."""

import uuid
from datetime import date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import func, select, update

from careerpilot.agent.jobs import Wanted, find_jobs
from careerpilot.db.models import Application, ApplicationEvent, Preferences
from careerpilot.jobs.search import read_viewer
from tests.agent_helpers import BERLIN, FERRIES, PIPELINES, SAUNAS, Opening, set_up
from tests.conftest import TokenFactory, auth

pytestmark = [pytest.mark.db, pytest.mark.usefixtures("db")]

HELSINKI = ZoneInfo("Europe/Helsinki")


class Board:
    """The API as one person sees it."""

    def __init__(self, client: httpx.AsyncClient, app: FastAPI, headers: dict[str, str]) -> None:
        self._client, self._app, self._headers = client, app, headers

    async def ask(self, method: str, path: str, **body: Any) -> httpx.Response:
        return await self._client.request(method, path, json=body or None, headers=self._headers)

    async def get(self, path: str, **params: Any) -> Any:
        response = await self._client.get(path, params=params, headers=self._headers)
        assert response.status_code == 200, response.text
        return response.json()

    async def save(self, job_id: int) -> str:
        """Returns the ID of the application."""
        response = await self.ask("PUT", f"/jobs/{job_id}/saved")
        assert response.status_code == 200, response.text
        return response.json()["id"]

    async def change(self, application: str, **body: Any) -> Any:
        response = await self.ask("PATCH", f"/applications/{application}", **body)
        assert response.status_code == 200, response.text
        return response.json()

    async def time_passes(self, **span: Any) -> None:
        """Everything so far happened this long ago."""
        async with self._app.state.sessionmaker() as session:
            await session.execute(
                update(ApplicationEvent).values(at=ApplicationEvent.at - timedelta(**span))
            )
            await session.commit()


@pytest.fixture
def user_id() -> uuid.UUID:
    return uuid.uuid4()


@pytest.fixture
async def ids(app: FastAPI, user_id: uuid.UUID) -> dict[Opening, int]:
    return await set_up(app, user_id)


@pytest.fixture
def board(
    client: httpx.AsyncClient, app: FastAPI, make_token: TokenFactory, user_id: uuid.UUID
) -> Board:
    return Board(client, app, auth(make_token(user_id=user_id)))


def stages(application: Any) -> list[tuple[str, str | None]]:
    """The oldest first."""
    moves = [event for event in application["events"] if event["kind"] == "stage"]
    return [(event["stage"], event["outcome"]) for event in reversed(moves)]


def today() -> date:
    return datetime.now(HELSINKI).date()


async def test_from_saved_to_an_offer(board: Board, ids: dict[Opening, int]) -> None:
    assert await board.get("/applications") == {"items": []}
    application = await board.save(ids[PIPELINES])
    await board.save(ids[FERRIES])

    items = (await board.get("/applications"))["items"]
    assert [item["job"]["title"] for item in items] == ["Backend Developer", "Data Engineer"]
    saved = items[1]
    assert saved["id"] == application
    assert (saved["stage"], saved["started"], saved["applied_on"]) == ("saved", False, None)
    assert saved["job"]["application"]["stage"] == "saved"
    assert saved["job"]["match"]["strength"] == "strong"

    await board.time_passes(days=2)
    applied = await board.change(application, stage="applied")
    assert (applied["stage"], applied["started"]) == ("applied", True)
    assert applied["apply_url"] == "https://job-boards.greenhouse.io/acme/jobs/1"
    assert applied["applied_on"] == today().isoformat()
    await board.time_passes(days=9)
    await board.change(application, stage="interview")
    await board.time_passes(days=9)
    offer = await board.change(application, stage="offer")
    assert stages(offer) == [
        ("saved", None),
        ("applied", None),
        ("interview", None),
        ("offer", None),
    ]
    assert not any(event["by_agent"] for event in offer["events"])
    # The day they applied stays what it was, and the one that moved last comes first.
    assert offer["applied_on"] == applied["applied_on"]
    items = (await board.get("/applications"))["items"]
    assert [item["stage"] for item in items] == ["offer", "saved"]
    # The job says so wherever it's shown.
    job = await board.get(f"/jobs/{ids[PIPELINES]}")
    assert (job["application"]["id"], job["application"]["stage"]) == (application, "offer")


async def test_a_slip_of_the_finger_leaves_no_trace(board: Board, ids: dict[Opening, int]) -> None:
    application = await board.save(ids[PIPELINES])
    # Dropped in the wrong column, then in the right one.
    await board.change(application, stage="interview")
    moved = await board.change(application, stage="applied")
    assert stages(moved) == [("saved", None), ("applied", None)]
    assert moved["applied_on"] == today().isoformat()
    # And all the way back.
    back = await board.change(application, stage="saved")
    assert stages(back) == [("saved", None)]
    assert back["applied_on"] is None
    assert back["moved_at"] == back["events"][0]["at"]
    # It's only saved again, so the bookmark can take it off.
    assert back["started"] is False
    # Moving it to where it is changes nothing.
    assert await board.change(application, stage="saved") == back

    # A move from another day stays in the history.
    await board.change(application, stage="applied")
    await board.time_passes(days=1)
    assert len(stages(await board.change(application, stage="saved"))) == 3


async def test_adding_an_application_from_a_while_ago(
    board: Board, ids: dict[Opening, int]
) -> None:
    # All in one go, and every step stays.
    application = await board.save(ids[PIPELINES])
    await board.change(application, stage="applied", applied_on="2026-11-30")
    await board.change(application, stage="interview")
    closed = await board.change(application, stage="closed", outcome="rejected")
    assert stages(closed) == [
        ("saved", None),
        ("applied", None),
        ("interview", None),
        ("closed", "rejected"),
    ]
    assert closed["applied_on"] == "2026-11-30"
    # Closing it was a mistake.
    again = await board.change(application, stage="interview")
    assert stages(again) == [("saved", None), ("applied", None), ("interview", None)]


async def test_moving_back_keeps_the_day_they_applied(
    app: FastAPI, board: Board, ids: dict[Opening, int]
) -> None:
    application = await board.save(ids[PIPELINES])
    await board.change(application, stage="applied", applied_on="2026-11-30")
    await board.time_passes(days=3)
    await board.change(application, stage="interview")
    await board.time_passes(days=3)
    assert (await board.change(application, stage="applied"))["applied_on"] == "2026-11-30"
    # They hadn't sent it after all, and do so now.
    await board.time_passes(days=3)
    assert (await board.change(application, stage="saved"))["applied_on"] is None
    await board.time_passes(days=3)
    now = await board.change(application, stage="applied")
    assert now["applied_on"] == today().isoformat()


async def test_the_day_is_the_one_where_they_live(
    app: FastAPI, board: Board, user_id: uuid.UUID, ids: dict[Opening, int]
) -> None:
    # The first place on earth where a day begins, 26 hours ahead of the last.
    async with app.state.sessionmaker() as session:
        await session.execute(
            update(Preferences)
            .where(Preferences.user_id == user_id)
            .values(timezone="Pacific/Kiritimati")
        )
        await session.commit()
    application = await board.save(ids[PIPELINES])
    there = datetime.now(ZoneInfo("Pacific/Kiritimati")).date()
    applied = await board.change(application, stage="applied")
    assert applied["applied_on"] == there.isoformat()


async def test_closing_and_opening_again(board: Board, ids: dict[Opening, int]) -> None:
    application = await board.save(ids[PIPELINES])
    await board.change(application, stage="applied")
    step = {"text": "Ask how it's going", "on": (today() + timedelta(days=7)).isoformat()}
    await board.change(application, next=step)
    await board.time_passes(days=1)

    for body in ({"stage": "closed"}, {"stage": "offer", "outcome": "rejected"}):
        refused = await board.ask("PATCH", f"/applications/{application}", **body)
        assert refused.status_code == 422
    closed = await board.change(application, stage="closed", outcome="rejected")
    assert (closed["stage"], closed["outcome"], closed["next"]) == ("closed", "rejected", None)
    # Another ending, a minute later.
    closed = await board.change(application, stage="closed", outcome="no_answer")
    assert stages(closed)[-1] == ("closed", "no_answer")
    assert len(stages(closed)) == 3

    # They call after all.
    await board.time_passes(days=20)
    again = await board.change(application, stage="interview")
    assert (again["outcome"], again["next"]) == (None, step)


async def test_what_comes_next(board: Board, ids: dict[Opening, int]) -> None:
    application = await board.save(ids[PIPELINES])
    deadline = {"text": "Apply before it closes", "on": "2027-01-14"}
    planned = await board.change(application, next=deadline)
    assert (planned["next"], planned["started"]) == (deadline, True)
    dropped = await board.change(application, next=None)
    assert (dropped["next"], dropped["started"]) == (None, False)
    await board.change(application, next=deadline)
    # Applying was the next step, so it's done.
    assert (await board.change(application, stage="applied"))["next"] is None

    meeting = {"text": "Interview with Laura", "on": (today() + timedelta(days=5)).isoformat()}
    await board.change(application, next=meeting)
    await board.time_passes(days=1)
    # One that's still ahead stays.
    assert (await board.change(application, stage="interview"))["next"] == meeting
    await board.change(application, next={"text": "Interview", "on": "2026-12-01"})
    await board.time_passes(days=1)
    assert (await board.change(application, stage="offer"))["next"] is None

    assert (await board.change(application, next={"text": " Answer them "}))["next"] == {
        "text": "Answer them",
        "on": None,
    }
    assert (await board.change(application, next=None))["next"] is None
    for wrong in ({"text": " "}, {"on": "2027-01-14"}, {"text": "x" * 161}):
        refused = await board.ask("PATCH", f"/applications/{application}", next=wrong)
        assert refused.status_code == 422


async def test_a_day_that_has_not_come(board: Board, ids: dict[Opening, int]) -> None:
    application = await board.save(ids[PIPELINES])
    late = (today() + timedelta(days=3)).isoformat()
    refused = await board.ask(
        "PATCH", f"/applications/{application}", stage="applied", applied_on=late
    )
    assert refused.status_code == 422
    assert [each["path"] for each in refused.json()["error"]["fields"]] == ["applied_on"]
    assert (await board.get(f"/applications/{application}"))["stage"] == "saved"


async def test_notes(board: Board, ids: dict[Opening, int]) -> None:
    application = await board.save(ids[PIPELINES])
    path = f"/applications/{application}/notes"
    first = await board.ask("POST", path, text="  Laura leads the team.\nCall her.  ")
    assert first.status_code == 201
    note = first.json()["events"][0]
    assert (note["kind"], note["text"]) == ("note", "Laura leads the team.\nCall her.")
    assert first.json()["started"] is True
    second = (await board.ask("POST", path, text="They use Kafka.")).json()["events"][0]

    edited = await board.ask("PUT", f"{path}/{note['id']}", text="Laura leads it.")
    events = edited.json()["events"]
    # Notes stay where they are when they change.
    assert [event["text"] for event in events] == ["They use Kafka.", "Laura leads it.", None]
    assert events[1]["edited_at"] is not None and events[0]["edited_at"] is None
    gone = await board.ask("DELETE", f"{path}/{second['id']}")
    assert [event["text"] for event in gone.json()["events"]] == ["Laura leads it.", None]

    last = await board.ask("DELETE", f"{path}/{note['id']}")
    assert last.json()["started"] is False

    # What happened isn't a note, and can't be changed like one.
    move = gone.json()["events"][-1]["id"]
    assert (await board.ask("PUT", f"{path}/{move}", text="Never")).status_code == 404
    assert (await board.ask("DELETE", f"{path}/{move}")).status_code == 404
    assert (await board.ask("POST", path, text="  ")).status_code == 422


async def test_a_job_with_something_in_its_application_stays(
    app: FastAPI, board: Board, ids: dict[Opening, int]
) -> None:
    application = await board.save(ids[PIPELINES])
    await board.ask("POST", f"/applications/{application}/notes", text="They use Kafka.")

    saved = f"/jobs/{ids[PIPELINES]}/saved"
    refused = await board.ask("DELETE", saved)
    assert (refused.status_code, refused.json()["error"]["code"]) == (409, "started")
    # Turning the job down hides it from the lists, but doesn't throw the note away.
    await board.ask("PUT", f"/jobs/{ids[PIPELINES]}/feedback", verdict="bad")
    assert len((await board.get("/applications"))["items"]) == 1

    assert (await board.ask("DELETE", f"/applications/{application}")).status_code == 204
    assert (await board.ask("GET", f"/applications/{application}")).status_code == 404
    assert (await board.get(f"/jobs/{ids[PIPELINES]}"))["application"] is None
    async with app.state.sessionmaker() as session:
        assert await session.scalar(select(func.count()).select_from(ApplicationEvent)) == 0
    assert (await board.ask("DELETE", saved)).status_code == 204


async def test_a_pasted_ad_with_an_application(board: Board, ids: dict[Opening, int]) -> None:
    ad = {
        "title": "Backend Developer",
        "company": "Puro",
        "text": "Puro keeps the water clean in forty towns.\n\nWe look for\n- Python\n- SQL\n" * 3,
    }
    job = (await board.ask("POST", "/jobs/paste", **ad)).json()["id"]
    application = await board.save(job)
    await board.change(application, stage="applied")
    refused = await board.ask("DELETE", f"/jobs/{job}")
    assert (refused.status_code, refused.json()["error"]["code"]) == (409, "started")
    await board.ask("DELETE", f"/applications/{application}")
    # One that's only saved goes along with the ad.
    await board.save(job)
    assert (await board.ask("DELETE", f"/jobs/{job}")).status_code == 204
    assert await board.get("/applications") == {"items": []}


async def test_lists_of_new_jobs_leave_out_what_is_on_the_board(
    app: FastAPI, board: Board, user_id: uuid.UUID, ids: dict[Opening, int]
) -> None:
    async def best() -> set[int]:
        return {item["id"] for item in (await board.get("/matches/best"))["items"]}

    async def agent_finds() -> set[int]:
        async with app.state.sessionmaker() as session:
            viewer = await read_viewer(session, user_id)
            found = await find_jobs(session, viewer, Wanted(places=["anywhere"]))
            return {row.job.id for row in found.rows}

    assert ids[PIPELINES] in await best()
    before = await board.get("/matches/best")
    application = await board.save(ids[PIPELINES])
    assert ids[PIPELINES] not in await best()
    after = await board.get("/matches/best")
    assert after["strong"] == before["strong"] == before["strong_left"]
    assert after["strong_left"] == before["strong_left"] - 1
    # The agent may still bring up a job they only saved, but not one they applied to.
    assert ids[PIPELINES] in await agent_finds()
    await board.change(application, stage="applied")
    assert ids[PIPELINES] not in await agent_finds()
    assert {ids[SAUNAS], ids[BERLIN]} <= await agent_finds()
    # The Jobs page has them all.
    listed = (await board.get("/jobs", places="all"))["items"]
    assert ids[PIPELINES] in {item["id"] for item in listed}


async def test_nobody_else_sees_it(
    client: httpx.AsyncClient,
    app: FastAPI,
    make_token: TokenFactory,
    board: Board,
    ids: dict[Opening, int],
) -> None:
    application = await board.save(ids[PIPELINES])
    note = await board.ask("POST", f"/applications/{application}/notes", text="Mine")
    note_id = note.json()["events"][0]["id"]
    other = Board(client, app, auth(make_token()))
    assert await other.get("/applications") == {"items": []}
    path = f"/applications/{application}"
    for method, where, body in (
        ("GET", path, {}),
        ("PATCH", path, {"stage": "applied"}),
        ("DELETE", path, {}),
        ("POST", f"{path}/notes", {"text": "Theirs"}),
        ("PUT", f"{path}/notes/{note_id}", {"text": "Theirs"}),
        ("DELETE", f"{path}/notes/{note_id}", {}),
    ):
        assert (await other.ask(method, where, **body)).status_code == 404, (method, where)
    # Nor through an application of their own.
    theirs = await other.save(ids[PIPELINES])
    assert theirs != application
    refused = await other.ask("PUT", f"/applications/{theirs}/notes/{note_id}", text="Theirs")
    assert refused.status_code == 404
    assert (await board.get(path))["events"][0]["text"] == "Mine"
    assert (await client.get("/applications")).status_code == 401


async def test_what_the_agent_saved_says_so(
    app: FastAPI, board: Board, user_id: uuid.UUID, ids: dict[Opening, int]
) -> None:
    from careerpilot.applications.board import keep

    async with app.state.sessionmaker() as session:
        for reason in ("You know Python.", "You built pipelines."):
            await keep(session, user_id, ids[PIPELINES], reason=reason, by_agent=True)
        await session.commit()
        assert await session.scalar(select(func.count()).select_from(Application)) == 1
    [item] = (await board.get("/applications"))["items"]
    # The last reason counts, and saving it twice is one event.
    assert item["reason"] == "You built pipelines."
    detail = await board.get(f"/applications/{item['id']}")
    assert [(event["stage"], event["by_agent"]) for event in detail["events"]] == [("saved", True)]
