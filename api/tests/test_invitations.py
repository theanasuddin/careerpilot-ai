"""An invited person who comes after the link in their invitation has run out."""

from collections.abc import AsyncIterator

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import text

from careerpilot.api import invitations
from careerpilot.core.limits import Limiter


@pytest.fixture
async def people(app: FastAPI, db: None) -> AsyncIterator[None]:
    """Supabase's own table, with the columns this is about."""
    async with app.state.engine.begin() as connection:
        await connection.execute(text("create schema auth"))
        await connection.execute(
            text(
                "create table auth.users (email text, invited_at timestamptz, "
                "email_confirmed_at timestamptz, deleted_at timestamptz, updated_at timestamptz)"
            )
        )
        await connection.execute(
            text(
                "insert into auth.users values "
                "('late@example.com', now() - interval '3 days', null, null, null), "
                "('here@example.com', now(), '2026-12-01', null, null), "
                "('uninvited@example.com', null, null, null, null), "
                "('gone@example.com', now(), null, now(), null)"
            )
        )
    yield
    async with app.state.engine.begin() as connection:
        await connection.execute(text("drop schema auth cascade"))


async def _confirmed(app: FastAPI) -> list[str]:
    async with app.state.sessionmaker() as session:
        # The one who had confirmed theirs before stays as they were.
        lately = text("select email from auth.users where email_confirmed_at > '2026-12-02'")
        return list((await session.scalars(lately)).all())


@pytest.mark.db
@pytest.mark.usefixtures("people")
async def test_they_can_ask_for_a_link_from_then_on(
    app: FastAPI, client: httpx.AsyncClient
) -> None:
    answer = await client.post("/invitations/renew", json={"email": " Late@Example.com "})
    assert (answer.status_code, answer.content) == (204, b"")
    assert await _confirmed(app) == ["late@example.com"]


@pytest.mark.db
@pytest.mark.usefixtures("people")
@pytest.mark.parametrize("who", ["here", "uninvited", "gone", "stranger", "%"])
async def test_nobody_else_gets_in_and_the_answer_does_not_tell(
    app: FastAPI, client: httpx.AsyncClient, who: str
) -> None:
    answer = await client.post("/invitations/renew", json={"email": f"{who}@example.com"})
    assert (answer.status_code, answer.content) == (204, b"")
    assert await _confirmed(app) == []


@pytest.mark.db
@pytest.mark.usefixtures("db")
async def test_without_supabase_there_is_nothing_to_renew(client: httpx.AsyncClient) -> None:
    answer = await client.post("/invitations/renew", json={"email": "late@example.com"})
    assert answer.status_code == 204


@pytest.mark.db
@pytest.mark.usefixtures("db")
async def test_one_address_can_only_try_so_often(
    client: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(invitations, "_renewals", Limiter(2, 60 * 60))
    codes = [
        (await client.post("/invitations/renew", json={"email": "a@example.com"})).status_code
        for _ in range(3)
    ]
    assert codes == [204, 204, 429]
