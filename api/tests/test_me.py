import uuid

import httpx
import pytest

from tests.conftest import TokenFactory, auth

pytestmark = [pytest.mark.db, pytest.mark.usefixtures("db")]


async def test_first_visit_creates_profile_and_default_preferences(
    client: httpx.AsyncClient, make_token: TokenFactory
) -> None:
    user_id = uuid.uuid4()
    token = make_token(user_id=user_id, email="anas@example.com")

    first = await client.get("/me", headers=auth(token))
    second = await client.get("/me", headers=auth(token))

    assert first.status_code == 200
    body = first.json()
    assert body["user_id"] == str(user_id)
    assert body["profile"]["email"] == "anas@example.com"
    assert body["preferences"]["alert_threshold"] == 85
    assert body["preferences"]["timezone"] == "Europe/Helsinki"
    assert second.json()["profile"] == body["profile"]


async def test_profile_update_trims_text_and_clears_blanks(
    client: httpx.AsyncClient, make_token: TokenFactory
) -> None:
    token = make_token()

    response = await client.put(
        "/me/profile",
        headers=auth(token),
        json={
            "full_name": "  Anas Uddin ",
            "headline": "",
            "city": "Tampere",
            "country": "Finland",
        },
    )

    assert response.status_code == 200
    profile = response.json()
    assert profile["full_name"] == "Anas Uddin"
    assert profile["headline"] is None
    assert profile["city"] == "Tampere"


async def test_preferences_update_removes_duplicates(
    client: httpx.AsyncClient, make_token: TokenFactory
) -> None:
    token = make_token()

    response = await client.put(
        "/me/preferences",
        headers=auth(token),
        json={
            "job_titles": ["Backend Developer", "backend developer", "Data Engineer"],
            "locations": ["Tampere", "Helsinki"],
            "work_modes": ["hybrid", "remote", "hybrid"],
            "seniority": "mid",
            "alert_threshold": 80,
        },
    )

    assert response.status_code == 200
    preferences = response.json()
    assert preferences["job_titles"] == ["Backend Developer", "Data Engineer"]
    assert preferences["work_modes"] == ["hybrid", "remote"]
    assert preferences["alert_threshold"] == 80


async def test_invalid_preferences_explain_what_to_fix(
    client: httpx.AsyncClient, make_token: TokenFactory
) -> None:
    response = await client.put(
        "/me/preferences",
        headers=auth(make_token()),
        json={"timezone": "Mars/Olympus", "alert_threshold": 20},
    )

    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "invalid_input"
    messages = {field["path"]: field["message"] for field in error["fields"]}
    assert set(messages) == {"timezone", "alert_threshold"}
    assert messages["timezone"] == "Pick a time zone from the list"


async def test_a_new_email_address_is_picked_up(
    client: httpx.AsyncClient, make_token: TokenFactory
) -> None:
    user_id = uuid.uuid4()
    await client.get("/me", headers=auth(make_token(user_id=user_id, email="old@example.com")))
    changed = await client.get(
        "/me", headers=auth(make_token(user_id=user_id, email="new@example.com"))
    )

    assert changed.status_code == 200
    assert changed.json()["profile"]["email"] == "new@example.com"


async def test_users_only_see_their_own_data(
    client: httpx.AsyncClient, make_token: TokenFactory
) -> None:
    anas = make_token(user_id=uuid.uuid4(), email="anas@example.com")
    tester = make_token(user_id=uuid.uuid4(), email="tester@example.com")

    await client.put("/me/profile", headers=auth(anas), json={"full_name": "Anas Uddin"})
    response = await client.get("/me", headers=auth(tester))

    assert response.json()["profile"]["full_name"] is None
    assert response.json()["email"] == "tester@example.com"


async def test_a_phone_number(client: httpx.AsyncClient, make_token: TokenFactory) -> None:
    me = auth(make_token(user_id=uuid.uuid4()))

    async def save(**values: str | None) -> httpx.Response:
        return await client.put("/me/profile", headers=me, json={"full_name": "Mira", **values})

    assert (await save(phone=" +358 40 123 4567 ")).json()["phone"] == "+358 40 123 4567"
    # A page or a CV that knows nothing about it leaves it alone.
    assert (await save()).json()["phone"] == "+358 40 123 4567"
    refused = await save(phone="call me")
    assert refused.status_code == 422
    assert refused.json()["error"]["fields"][0]["path"] == "phone"
    assert (await save(phone="")).json()["phone"] is None
