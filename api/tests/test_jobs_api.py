import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
import pytest
from fastapi import FastAPI

from landswell.jobs.ingest import ingest_board
from tests.conftest import TokenFactory, auth
from tests.jobs_helpers import add_company, posting

pytestmark = [pytest.mark.db, pytest.mark.usefixtures("db")]

NOW = datetime.now(UTC)


@pytest.fixture
async def seeded(db: None, app: FastAPI) -> None:
    async with app.state.sessionmaker() as session:
        wolt = await add_company(session, "wolt", website="https://wolt.com")
        await ingest_board(
            session,
            wolt,
            [
                posting(
                    "1",
                    title="Senior Data Engineer",
                    published_at=NOW - timedelta(days=2),
                ),
                posting(
                    "2",
                    title="Backend Engineer",
                    description_html="<p>Kotlin services for courier logistics.</p>" * 3,
                    locations=["Berlin, Germany"],
                    work_mode="onsite",
                    published_at=NOW - timedelta(days=20),
                ),
                posting(
                    "3",
                    title="Site Reliability Engineer",
                    description_html="<p>Kubernetes on call for the platform.</p>",
                    locations=["Home based - EMEA"],
                    work_mode="remote",
                    published_at=NOW - timedelta(days=1),
                ),
            ],
        )
        relex = await add_company(session, "relex", name="RELEX Solutions")
        await ingest_board(
            session,
            relex,
            [
                posting(
                    "10",
                    title="Data Science Intern",
                    description_html="<p>Forecasting with Python and machine learning.</p>",
                    employment_type="internship",
                    work_mode=None,
                    published_at=NOW - timedelta(days=5),
                )
            ],
        )
        await session.commit()


async def get_jobs(client: httpx.AsyncClient, token: str, **params: Any) -> dict:
    response = await client.get("/jobs", params=params, headers=auth(token))
    assert response.status_code == 200, response.text
    return response.json()


def titles(body: dict) -> list[str]:
    return [item["title"] for item in body["items"]]


@pytest.mark.usefixtures("seeded")
async def test_jobs_are_listed_newest_first(
    client: httpx.AsyncClient, make_token: TokenFactory
) -> None:
    body = await get_jobs(client, make_token())

    assert body["total"] == 4
    assert titles(body) == [
        "Site Reliability Engineer",
        "Senior Data Engineer",
        "Data Science Intern",
        "Backend Engineer",
    ]
    first = body["items"][0]
    assert first["company"] == {
        "id": first["company"]["id"],
        "slug": "wolt",
        "name": "Wolt",
        "website": "https://wolt.com",
    }
    assert first["location_scope"] == "europe"
    assert "description_html" not in first


@pytest.mark.usefixtures("seeded")
async def test_search_finds_words_in_the_title_and_the_ad(
    client: httpx.AsyncClient, make_token: TokenFactory
) -> None:
    token = make_token()

    assert titles(await get_jobs(client, token, q="kotlin")) == ["Backend Engineer"]
    assert titles(await get_jobs(client, token, q="data engineer")) == ["Senior Data Engineer"]
    assert titles(await get_jobs(client, token, q="forecast")) == ["Data Science Intern"]
    assert (await get_jobs(client, token, q="the"))["total"] == 4


@pytest.mark.usefixtures("seeded")
async def test_filters(client: httpx.AsyncClient, make_token: TokenFactory) -> None:
    token = make_token()

    finland = await get_jobs(client, token, country="FI")
    # Remote across Europe counts for every European country.
    assert titles(finland) == [
        "Site Reliability Engineer",
        "Senior Data Engineer",
        "Data Science Intern",
    ]
    assert titles(await get_jobs(client, token, country="de")) == [
        "Site Reliability Engineer",
        "Backend Engineer",
    ]
    assert titles(await get_jobs(client, token, work_mode=["remote", "onsite"])) == [
        "Site Reliability Engineer",
        "Backend Engineer",
    ]
    assert titles(await get_jobs(client, token, employment_type="internship")) == [
        "Data Science Intern"
    ]
    assert titles(await get_jobs(client, token, company="relex")) == ["Data Science Intern"]
    assert (await get_jobs(client, token, posted_within=7))["total"] == 3
    page = await get_jobs(client, token, limit=2, offset=2)
    assert (page["total"], titles(page)) == (4, ["Data Science Intern", "Backend Engineer"])


@pytest.mark.usefixtures("seeded")
async def test_companies_to_skip(client: httpx.AsyncClient, make_token: TokenFactory) -> None:
    token = make_token()

    async def skip(*names: str) -> None:
        saved = await client.put(
            "/me/preferences", json={"excluded_companies": names}, headers=auth(token)
        )
        assert saved.status_code == 200, saved.text

    await skip("relex")
    assert "Data Science Intern" not in titles(await get_jobs(client, token))
    assert (await get_jobs(client, token))["total"] == 3
    # Choosing the employer shows its jobs after all.
    assert titles(await get_jobs(client, token, company="relex")) == ["Data Science Intern"]
    # Someone else still sees them.
    assert (await get_jobs(client, make_token(uuid.uuid4())))["total"] == 4

    # Part of a word is not the employer's name.
    await skip("Rel", "W%")
    assert (await get_jobs(client, token))["total"] == 4


@pytest.mark.usefixtures("seeded")
async def test_bad_filters_are_rejected(
    client: httpx.AsyncClient, make_token: TokenFactory
) -> None:
    response = await client.get(
        "/jobs", params={"work_mode": "moon", "limit": 500}, headers=auth(make_token())
    )

    assert response.status_code == 422


@pytest.mark.usefixtures("seeded")
async def test_filter_options_have_counts(
    client: httpx.AsyncClient, make_token: TokenFactory
) -> None:
    response = await client.get("/jobs/filters", headers=auth(make_token()))

    body = response.json()
    assert body["open_jobs"] == 4
    assert body["company_count"] == 2
    assert body["last_refreshed_at"] is not None
    assert body["countries"] == [
        {"value": "FI", "label": "Finland", "count": 2},
        {"value": "DE", "label": "Germany", "count": 1},
    ]
    assert body["companies"] == [
        {"value": "relex", "label": "RELEX Solutions", "count": 1},
        {"value": "wolt", "label": "Wolt", "count": 3},
    ]
    assert {f["value"]: f["count"] for f in body["work_modes"]} == {
        "hybrid": 1,
        "onsite": 1,
        "remote": 1,
    }
    assert body["employment_types"][0] == {"value": "full_time", "label": "Full-time", "count": 3}


async def test_every_ad_language_is_a_filter_choice(
    app: FastAPI, client: httpx.AsyncClient, make_token: TokenFactory
) -> None:
    async with app.state.sessionmaker() as session:
        company = await add_company(session, "solita")
        await ingest_board(
            session,
            company,
            [
                posting("1"),
                posting("2", title="Utvecklare", description_html="<p>Kort.</p>", language="se"),
                posting("3", title="Développeur", description_html="<p>Court.</p>", language="fr"),
                posting("4", title="Developer", description_html="<p>Short.</p>", language="xx"),
            ],
        )
        await session.commit()

    response = await client.get("/jobs/filters", headers=auth(make_token()))

    assert sorted((f["value"], f["label"]) for f in response.json()["languages"]) == [
        ("en", "English"),
        ("fr", "French"),
        ("sv", "Swedish"),
        ("xx", "XX"),
    ]


@pytest.mark.usefixtures("seeded")
async def test_job_detail(client: httpx.AsyncClient, make_token: TokenFactory) -> None:
    token = make_token()
    listed = await get_jobs(client, token, q="kotlin")
    job_id = listed["items"][0]["id"]

    response = await client.get(f"/jobs/{job_id}", headers=auth(token))
    missing = await client.get("/jobs/999999", headers=auth(token))

    body = response.json()
    assert body["description_html"].startswith("<p>Kotlin services")
    assert body["url"] == "https://job-boards.greenhouse.io/wolt/jobs/2"
    assert body["countries"] == ["DE"]
    assert missing.status_code == 404
    assert missing.json()["error"]["message"] == "We couldn't find that job."


async def test_jobs_need_a_signed_in_user(client: httpx.AsyncClient) -> None:
    assert (await client.get("/jobs")).status_code == 401
    assert (await client.post("/jobs/look", json={"text": "https://x.y/z"})).status_code == 401


@pytest.mark.usefixtures("seeded")
async def test_companies(client: httpx.AsyncClient, make_token: TokenFactory) -> None:
    response = await client.get("/companies", headers=auth(make_token()))

    body = response.json()
    assert [(c["name"], c["open_jobs"]) for c in body] == [("RELEX Solutions", 1), ("Wolt", 3)]
