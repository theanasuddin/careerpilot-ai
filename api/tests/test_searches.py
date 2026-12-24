"""Searches that someone keeps under a name."""

import uuid
from typing import Any

import httpx
import pytest
from fastapi import FastAPI

from careerpilot.jobs.ingest import ingest_board
from tests.conftest import TokenFactory, auth
from tests.jobs_helpers import add_company, posting

pytestmark = [pytest.mark.db, pytest.mark.usefixtures("db")]

BERLIN = {"locations": ["Berlin, Germany"], "work_mode": "onsite"}


class Person:
    def __init__(self, client: httpx.AsyncClient, token: str) -> None:
        self.client = client
        self.headers = auth(token)

    async def ask(self, method: str, path: str, status: int = 200, **more: Any) -> Any:
        answer = await self.client.request(method, path, headers=self.headers, **more)
        assert answer.status_code == status, answer.text
        return None if status == 204 else answer.json()

    async def save(self, name: str, status: int = 200, **filters: Any) -> dict[str, Any]:
        body = {"name": name, "filters": filters}
        return await self.ask("POST", "/searches", status, json=body)

    async def searches(self) -> list[dict[str, Any]]:
        return (await self.ask("GET", "/searches"))["items"]

    async def new(self) -> dict[str, int]:
        return {each["name"]: each["new_jobs"] for each in await self.searches()}


@pytest.fixture
def person(client: httpx.AsyncClient, make_token: TokenFactory) -> Person:
    return Person(client, make_token())


async def bring(app: FastAPI, *jobs: tuple[str, dict[str, Any]], company: str = "wolt") -> None:
    """The board lists these and no others."""
    async with app.state.sessionmaker() as session:
        employer = await add_company(session, company)
        found = [
            posting(f"{company}{index}", title=title, description_html=f"<p>{title}</p>", **fields)
            for index, (title, fields) in enumerate(jobs)
        ]
        await ingest_board(session, employer, found)
        await session.commit()


async def test_what_is_new_in_it(app: FastAPI, person: Person) -> None:
    await bring(app, ("Data Engineer", BERLIN))
    saved = await person.save("  Data in   Berlin ", country=["DE"], q="data")
    assert (saved["name"], saved["new_jobs"]) == ("Data in Berlin", 0)
    assert saved["filters"]["country"] == ["DE"] and saved["filters"]["fit"] == []
    await person.save("Everything")
    assert await person.new() == {"Data in Berlin": 0, "Everything": 0}

    await bring(app, ("Data Scientist", BERLIN), ("Data Analyst", {}), company="relex")
    assert await person.new() == {"Data in Berlin": 1, "Everything": 2}

    # The list behind the number has just as many.
    search = (await person.searches())[0]
    asked = {"country": "DE", "q": "data", "new_since": search["looked_at"]}
    listed = await person.ask("GET", "/jobs", params=asked)
    assert [job["title"] for job in listed["items"]] == ["Data Scientist"]

    await person.ask("POST", f"/searches/{search['id']}/looked", 204)
    assert await person.new() == {"Data in Berlin": 0, "Everything": 2}


async def test_what_is_not_new(app: FastAPI, person: Person) -> None:
    await person.save("Everything")
    ad = {
        "title": "Data Engineer",
        "company": "Kuusi Oy",
        "text": "Python and SQL in Tampere. " * 9,
    }
    await person.ask("POST", "/jobs/paste", json=ad)
    await person.ask("PUT", "/me/preferences", json={"excluded_companies": ["relex"]})
    await bring(app, ("Data Analyst", {}), company="relex")

    # An ad they pasted in themselves, and one of an employer they skip.
    assert await person.new() == {"Everything": 0}


async def test_the_same_name_again(person: Person) -> None:
    # What's new since some day isn't part of a search.
    first = await person.save("Berlin", country=["DE"], new_since="2026-12-22T18:40:00Z")
    assert "new_since" not in first["filters"]
    await person.save("Helsinki", country=["FI"])
    again = await person.save("BERLIN", country=["DE"], work_mode=["remote"])

    assert again["id"] == first["id"]
    assert [each["name"] for each in await person.searches()] == ["BERLIN", "Helsinki"]
    assert (await person.searches())[0]["filters"]["work_mode"] == ["remote"]


async def test_there_is_room_for_so_many(person: Person) -> None:
    most = (await person.ask("GET", "/searches"))["most"]
    for number in range(most):
        await person.save(f"Search {number}")
    refused = await person.save("One more", 409)
    assert refused["error"]["code"] == "too_many_searches"

    # One that's there can still change, and one that goes makes room.
    changed = await person.save("search 3", q="python")
    await person.ask("DELETE", f"/searches/{changed['id']}", 204)
    await person.save("One more")
    assert len(await person.searches()) == most


async def test_nobody_else_has_them(
    client: httpx.AsyncClient, make_token: TokenFactory, person: Person
) -> None:
    saved = await person.save("Berlin", country=["DE"])
    other = Person(client, make_token(uuid.uuid4()))

    assert await other.searches() == []
    await other.ask("POST", f"/searches/{saved['id']}/looked", 404)
    await other.ask("DELETE", f"/searches/{saved['id']}", 404)
    assert len(await person.searches()) == 1


@pytest.mark.parametrize(
    ("body", "field"),
    [
        ({"name": "   ", "filters": {}}, "name"),
        ({"name": "x" * 61, "filters": {}}, "name"),
        ({"name": "Moon", "filters": {"work_mode": ["moon"]}}, "filters.work_mode.0"),
    ],
)
async def test_what_cannot_be_saved(person: Person, body: dict[str, Any], field: str) -> None:
    refused = await person.ask("POST", "/searches", 422, json=body)
    assert [each["path"] for each in refused["error"]["fields"]] == [field]
