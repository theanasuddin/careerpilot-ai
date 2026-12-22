"""The bookmark on a job, which puts it on the board and takes it off again."""

import uuid
from datetime import UTC, datetime
from typing import Any

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import update

from careerpilot.db.models import Application, Job
from tests.agent_helpers import BERLIN, PIPELINES, SALES, SAUNAS, Opening, set_up
from tests.conftest import TokenFactory, auth

pytestmark = [pytest.mark.db, pytest.mark.usefixtures("db")]


@pytest.fixture
def user_id() -> uuid.UUID:
    return uuid.uuid4()


@pytest.fixture
def headers(make_token: TokenFactory, user_id: uuid.UUID) -> dict[str, str]:
    return auth(make_token(user_id=user_id))


@pytest.fixture
async def ids(app: FastAPI, user_id: uuid.UUID) -> dict[Opening, int]:
    return await set_up(app, user_id, excluded_companies=["Borealis"])


async def get(client: httpx.AsyncClient, headers: dict[str, str], path: str, **params: Any) -> Any:
    response = await client.get(path, params=params, headers=headers)
    assert response.status_code == 200, response.text
    return response.json()


async def on_the_board(client: httpx.AsyncClient, headers: dict[str, str]) -> set[int]:
    items = (await get(client, headers, "/applications"))["items"]
    return {item["job"]["id"] for item in items}


async def test_saving_and_unsaving(
    client: httpx.AsyncClient, headers: dict[str, str], ids: dict[Opening, int]
) -> None:
    path = f"/jobs/{ids[PIPELINES]}/saved"
    assert (await get(client, headers, "/jobs"))["items"][0]["application"] is None

    first = await client.put(path, headers=headers)
    assert first.status_code == 200
    assert (first.json()["stage"], first.json()["reason"]) == ("saved", None)
    # A second click changes nothing.
    assert (await client.put(path, headers=headers)).json() == first.json()

    assert (await get(client, headers, "/jobs"))["items"][0]["application"] == first.json()
    assert (await get(client, headers, f"/jobs/{ids[PIPELINES]}"))["application"] == first.json()
    assert await on_the_board(client, headers) == {ids[PIPELINES]}
    assert (await client.delete(path, headers=headers)).status_code == 204
    assert await on_the_board(client, headers) == set()


async def test_the_board_has_every_saved_job(
    app: FastAPI,
    client: httpx.AsyncClient,
    headers: dict[str, str],
    ids: dict[Opening, int],
) -> None:
    for opening in (BERLIN, SAUNAS, SALES):
        await client.put(f"/jobs/{ids[opening]}/saved", headers=headers)
    async with app.state.sessionmaker() as session:
        closed = update(Job).where(Job.id == ids[SALES]).values(closed_at=datetime.now(UTC))
        await session.execute(closed)
        await session.commit()

    # One is abroad, one at an employer they hide, and one has closed.
    assert await on_the_board(client, headers) == {ids[BERLIN], ids[SAUNAS], ids[SALES]}


async def test_saving_and_turning_down_undo_each_other(
    client: httpx.AsyncClient, headers: dict[str, str], ids: dict[Opening, int]
) -> None:
    job = f"/jobs/{ids[PIPELINES]}"
    await client.put(f"{job}/saved", headers=headers)
    await client.put(f"{job}/feedback", json={"verdict": "bad"}, headers=headers)
    now = await get(client, headers, job)
    assert (now["application"], now["feedback"]) == (None, "bad")

    await client.put(f"{job}/saved", headers=headers)
    now = await get(client, headers, job)
    assert now["application"] is not None and now["feedback"] is None
    # A good word about it stays.
    await client.put(f"{job}/feedback", json={"verdict": "good"}, headers=headers)
    await client.put(f"{job}/saved", headers=headers)
    assert (await get(client, headers, job))["feedback"] == "good"


async def test_the_agents_reason_stays(
    app: FastAPI,
    client: httpx.AsyncClient,
    headers: dict[str, str],
    user_id: uuid.UUID,
    ids: dict[Opening, int],
) -> None:
    async with app.state.sessionmaker() as session:
        session.add(Application(user_id=user_id, job_id=ids[PIPELINES], reason="You know Python."))
        await session.commit()
    again = await client.put(f"/jobs/{ids[PIPELINES]}/saved", headers=headers)
    assert again.json()["reason"] == "You know Python."


async def test_each_person_has_their_own_list(
    client: httpx.AsyncClient,
    make_token: TokenFactory,
    headers: dict[str, str],
    ids: dict[Opening, int],
) -> None:
    # Someone who has never opened the app before this request.
    other = auth(make_token())
    path = f"/jobs/{ids[PIPELINES]}/saved"
    assert (await client.put(path, headers=other)).status_code == 200
    assert await on_the_board(client, headers) == set()
    assert (await client.delete(path, headers=headers)).status_code == 204
    assert await on_the_board(client, other) == {ids[PIPELINES]}
    assert (await client.put("/jobs/0/saved", headers=headers)).status_code == 404
    assert (await client.put(path)).status_code == 401
