"""Editing the structured profile."""

import uuid
from typing import Any

import httpx
import pytest

from careerpilot.profile.shapes import tidy_skills
from tests.conftest import TokenFactory, auth

JOB = {
    "title": " Data Engineer ",
    "organization": "Wolt",
    "location": "",
    "start_date": "2024-06",
    "is_current": True,
    "end_date": "2025",
    "url": "wolt.com/careers",
    "highlights": ["Built pipelines", "  Ran them  "],
}


@pytest.mark.db
@pytest.mark.usefixtures("db")
class TestProfile:
    async def test_a_new_profile_is_empty(
        self, client: httpx.AsyncClient, make_token: TokenFactory
    ) -> None:
        body = (await client.get("/profile", headers=auth(make_token()))).json()
        assert (body["items"], body["skills"], body["languages"], body["links"]) == ([], [], [], [])

    async def test_items_are_saved_in_order(
        self, client: httpx.AsyncClient, make_token: TokenFactory
    ) -> None:
        headers = auth(make_token(uuid.uuid4()))
        body = {"items": [JOB, {"title": "Intern", "end_date": "2023"}]}

        response = await client.put("/profile/items/experience", json=body, headers=headers)

        assert response.status_code == 200, response.text
        first, second = response.json()["items"]
        assert first == {
            "id": first["id"],
            "kind": "experience",
            "title": "Data Engineer",
            "organization": "Wolt",
            "location": None,
            "start_date": "2024-06",
            "end_date": None,  # It's the current job.
            "is_current": True,
            "url": "https://wolt.com/careers",
            "highlights": ["Built pipelines", "Ran them"],
        }
        assert second["title"] == "Intern"

        # Another list leaves this one alone, and saving again replaces it.
        await client.put(
            "/profile/items/education", json={"items": [{"title": "MSc"}]}, headers=headers
        )
        body = {"items": [{"title": "Intern"}]}
        items = (await client.put("/profile/items/experience", json=body, headers=headers)).json()[
            "items"
        ]
        assert [(item["kind"], item["title"]) for item in items] == [
            ("education", "MSc"),
            ("experience", "Intern"),
        ]

    @pytest.mark.parametrize(
        ("change", "path"),
        [
            ({"title": ""}, "items.0.title"),
            ({"start_date": "06/2024"}, "items.0.start_date"),
            ({"start_date": "2024-13"}, "items.0.start_date"),
            ({"is_current": False, "end_date": "2023"}, "items.0"),
            ({"url": "javascript:alert(1)"}, "items.0.url"),
            ({"url": "not a link"}, "items.0.url"),
            ({"highlights": ["x" * 1001]}, "items.0.highlights.0"),
        ],
    )
    async def test_mistakes_point_at_the_field(
        self,
        client: httpx.AsyncClient,
        make_token: TokenFactory,
        change: dict[str, Any],
        path: str,
    ) -> None:
        response = await client.put(
            "/profile/items/experience", json={"items": [JOB | change]}, headers=auth(make_token())
        )
        assert response.status_code == 422
        assert [field["path"] for field in response.json()["error"]["fields"]] == [path]

    async def test_unknown_lists_are_refused(
        self, client: httpx.AsyncClient, make_token: TokenFactory
    ) -> None:
        response = await client.put(
            "/profile/items/hobbies", json={"items": []}, headers=auth(make_token())
        )
        assert response.status_code == 422

    async def test_skills_and_languages(
        self, client: httpx.AsyncClient, make_token: TokenFactory
    ) -> None:
        headers = auth(make_token(uuid.uuid4()))

        skills = (
            await client.put(
                "/profile/skills",
                json={"skills": ["postgres", "K8s", "PostgreSQL", "Beekeeping"]},
                headers=headers,
            )
        ).json()["skills"]
        assert [(skill["name"], skill["group"]) for skill in skills] == [
            ("PostgreSQL", "Databases"),
            ("Kubernetes", "Cloud and DevOps"),
            ("Beekeeping", None),
        ]

        spoken = [{"code": "en", "level": "c1"}, {"code": "fi", "level": "a2"}]
        body = (
            await client.put("/profile/languages", json={"languages": spoken}, headers=headers)
        ).json()
        assert body["languages"] == spoken
        assert len(body["skills"]) == 3

        wrong = [{"code": "klingon", "level": "c1"}]
        response = await client.put(
            "/profile/languages", json={"languages": wrong}, headers=headers
        )
        assert response.status_code == 422

    async def test_links_on_the_profile(
        self, client: httpx.AsyncClient, make_token: TokenFactory
    ) -> None:
        links = ["github.com/me", " ", "https://github.com/me", "https://me.dev/"]
        body = (
            await client.put("/me/profile", json={"links": links}, headers=auth(make_token()))
        ).json()
        assert body["links"] == ["https://github.com/me", "https://me.dev/"]

    async def test_people_only_see_their_own_profile(
        self, client: httpx.AsyncClient, make_token: TokenFactory
    ) -> None:
        mine, theirs = auth(make_token(uuid.uuid4())), auth(make_token(uuid.uuid4()))
        await client.put("/profile/skills", json={"skills": ["Go"]}, headers=mine)
        await client.put("/profile/skills", json={"skills": ["Rust"]}, headers=theirs)

        body = (await client.get("/profile", headers=mine)).json()
        assert [skill["name"] for skill in body["skills"]] == ["Go"]


def test_skills_joined_with_a_slash_are_two_skills() -> None:
    assert [name for _, name in tidy_skills(["Agile/Scrum", "CI/CD", "TCP/Whatever"])] == [
        "Agile",
        "Scrum",
        "CI/CD",
        "TCP/Whatever",
    ]
