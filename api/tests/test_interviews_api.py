"""The interviews of an application: added, moved, removed, and as a file for a calendar."""

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import update

from landswell.db.models import Application, Preferences
from landswell.interviews.planned import MOST
from tests.agent_helpers import FERRIES, PIPELINES, Opening, set_up
from tests.conftest import TokenFactory, auth
from tests.test_applications import Board

pytestmark = [pytest.mark.db, pytest.mark.usefixtures("db")]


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


def ahead(days: int) -> str:
    return (datetime.now(UTC).date() + timedelta(days=days)).isoformat()


async def add(board: Board, application: str, **said: Any) -> Any:
    said = {"name": "Technical interview", "on": ahead(3), "at": "13:00"} | said
    response = await board.ask("POST", f"/applications/{application}/interviews", **said)
    assert response.status_code == 201, response.text
    return response.json()


async def test_an_invitation_moves_the_application_on(
    board: Board, ids: dict[Opening, int]
) -> None:
    application = await board.save(ids[PIPELINES])
    await board.change(application, stage="applied")
    said = await add(
        board,
        application,
        kind="video",
        minutes=60,
        place="https://meet.example.com/abc",
        people=["Petra Salo, Team Lead"],
        notes="Bring a data model",
    )
    assert said["stage"] == "interview"
    (interview,) = said["interviews"]
    assert said["interview"] == interview
    assert interview == {
        "id": interview["id"],
        "name": "Technical interview",
        "on": ahead(3),
        "at": "13:00",
        "kind": "video",
        "minutes": 60,
        "place": "https://meet.example.com/abc",
        "people": ["Petra Salo, Team Lead"],
        "notes": "Bring a data model",
        "over": False,
    }
    (listed,) = (await board.get("/applications"))["items"]
    assert listed["interview"] == interview


async def test_the_next_one_is_the_first_that_is_not_over(
    board: Board, ids: dict[Opening, int]
) -> None:
    application = await board.save(ids[PIPELINES])
    await add(board, application, name="Final interview", on=ahead(9))
    await add(board, application, name="First call", on=ahead(-4))
    said = await add(board, application, name="Technical interview", on=ahead(2))
    assert [(each["name"], each["over"]) for each in said["interviews"]] == [
        ("First call", True),
        ("Technical interview", False),
        ("Final interview", False),
    ]
    assert said["interview"]["name"] == "Technical interview"
    closed = await board.change(application, stage="closed", outcome="rejected")
    assert closed["interview"] is None
    assert len(closed["interviews"]) == 3


async def test_an_offer_stays_an_offer(board: Board, ids: dict[Opening, int]) -> None:
    application = await board.save(ids[PIPELINES])
    await board.change(application, stage="offer")
    assert (await add(board, application))["stage"] == "offer"


async def test_moves_and_goes_away(board: Board, ids: dict[Opening, int]) -> None:
    application = await board.save(ids[PIPELINES])
    said = await add(board, application, place="Satamakatu 5, Tampere", minutes=45)
    path = f"/interviews/{said['interview']['id']}"
    moved = await board.ask("PUT", path, name="Technical interview", on=ahead(4), at="09:30")
    assert moved.status_code == 200, moved.text
    interview = moved.json()["interview"]
    assert (interview["on"], interview["at"], interview["place"]) == (ahead(4), "09:30", None)
    gone = await board.ask("DELETE", path)
    assert gone.json()["interviews"] == []
    assert (await board.ask("DELETE", path)).status_code == 404


async def test_a_step_for_the_same_talk_goes(board: Board, ids: dict[Opening, int]) -> None:
    first, second = await board.save(ids[PIPELINES]), await board.save(ids[FERRIES])
    await board.change(first, stage="interview")
    await board.change(second, stage="interview")
    await board.change(first, next={"text": "Technical interview, 13:00 on Teams", "on": ahead(3)})
    await board.change(second, next={"text": "Prepare for the interview", "on": ahead(3)})
    assert (await add(board, first))["next"] is None
    assert (await add(board, second))["next"]["text"] == "Prepare for the interview"


async def test_an_interview_is_something_to_lose(
    app: FastAPI, board: Board, ids: dict[Opening, int]
) -> None:
    """A job with one can't be let go of by pressing Saved again."""
    application = await board.save(ids[PIPELINES])
    said = await add(board, application)
    async with app.state.sessionmaker() as session:
        kept = await session.get(Application, uuid.UUID(application))
        assert kept.started
    await board.ask("DELETE", f"/interviews/{said['interview']['id']}")


async def test_what_does_not_go(board: Board, ids: dict[Opening, int]) -> None:
    application = await board.save(ids[PIPELINES])
    path = f"/applications/{application}/interviews"
    for wrong in ({"name": " "}, {"at": "25:00"}, {"minutes": 0}, {"kind": "letter"}):
        said = {"name": "First call", "on": ahead(1)} | wrong
        assert (await board.ask("POST", path, **said)).status_code == 422, wrong
    for _ in range(MOST):
        await add(board, application)
    full = await board.ask("POST", path, name="One more", on=ahead(1))
    assert (full.status_code, full.json()["error"]["code"]) == (409, "too_many_interviews")


async def test_nobody_else_sees_it(
    board: Board,
    client: httpx.AsyncClient,
    make_token: TokenFactory,
    ids: dict[Opening, int],
) -> None:
    application = await board.save(ids[PIPELINES])
    interview = (await add(board, application))["interview"]["id"]
    others = auth(make_token(user_id=uuid.uuid4()))
    body = {"name": "First call", "on": ahead(1)}
    for method, path, sent in (
        ("POST", f"/applications/{application}/interviews", body),
        ("PUT", f"/interviews/{interview}", body),
        ("DELETE", f"/interviews/{interview}", None),
        ("GET", f"/interviews/{interview}/calendar", None),
    ):
        response = await client.request(method, path, json=sent, headers=others)
        assert response.status_code == 404, path


async def test_the_day_ends_where_they_live(
    app: FastAPI, board: Board, ids: dict[Opening, int], user_id: uuid.UUID
) -> None:
    """What's over on an island in the Pacific is still ahead in Helsinki."""
    application = await board.save(ids[PIPELINES])
    there = datetime.now(ZoneInfo("Pacific/Kiritimati")) - timedelta(hours=2)
    when = {"on": f"{there:%Y-%m-%d}", "at": f"{there:%H:%M}"}
    said = await add(board, application, name="First call", **when)
    assert not said["interviews"][0]["over"]
    async with app.state.sessionmaker() as session:
        await session.execute(
            update(Preferences)
            .where(Preferences.user_id == user_id)
            .values(timezone="Pacific/Kiritimati")
        )
        await session.commit()
    said = await add(board, application, name="Second call", **when)
    assert [each["over"] for each in said["interviews"]] == [True, True]


async def test_a_file_for_the_calendar(board: Board, ids: dict[Opening, int]) -> None:
    application = await board.save(ids[PIPELINES])
    said = await add(
        board,
        application,
        on="2027-01-14",
        minutes=90,
        place="Satamakatu 5; 33200 Tampere, Finland",
        people=["Petra Salo, Team Lead", "Joonas Virta"],
        notes="Bring a data model.\nAsk about the \u00e4iti\u00e4 \U0001f600 team, which is a word "
        "that makes this line much too long for a calendar",
    )
    file = await board.ask("GET", f"/interviews/{said['interviews'][0]['id']}/calendar")
    assert file.headers["content-type"].startswith("text/calendar")
    assert file.headers["content-disposition"].endswith(".ics")
    lines = file.content.decode().split("\r\n")
    assert all(len(line.encode()) <= 75 for line in lines)
    whole = file.content.decode().replace("\r\n ", "").split("\r\n")
    assert "DTSTART:20270114T110000Z" in whole
    assert "DTEND:20270114T123000Z" in whole
    assert "LOCATION:Satamakatu 5\\; 33200 Tampere\\, Finland" in whole
    about = next(line for line in whole if line.startswith("DESCRIPTION:"))
    assert "With Petra Salo\\, Team Lead\\; Joonas Virta" in about
    assert "\\nBring a data model.\\nAsk about the \u00e4iti\u00e4 \U0001f600 team" in about
    assert f"/applications/{application}/interview" in about


async def test_a_day_without_a_time_is_a_whole_day(board: Board, ids: dict[Opening, int]) -> None:
    application = await board.save(ids[PIPELINES])
    said = await add(board, application, on="2027-01-31", at=None)
    file = await board.ask("GET", f"/interviews/{said['interviews'][0]['id']}/calendar")
    assert "DTSTART;VALUE=DATE:20270131\r\nDTEND;VALUE=DATE:20270201\r\n" in file.text


async def test_reads_an_invitation(board: Board, ids: dict[Opening, int]) -> None:
    day = datetime.now(UTC).date() + timedelta(days=5)
    said = await board.ask(
        "POST",
        "/interviews/read",
        text=f"See you on {day:%A %-d %B} at 13:00-14:00 on Teams, with Petra Salo (Team Lead)!",
    )
    assert said.status_code == 200, said.text
    assert said.json() == {
        "name": None,
        "kind": "video",
        "moments": [{"on": day.isoformat(), "at": "13:00", "minutes": 60}],
        "place": "Microsoft Teams",
        "people": ["Petra Salo, Team Lead"],
        "notes": None,
        "remarks": [],
    }
    assert (await board.ask("POST", "/interviews/read", text=" ")).status_code == 422
