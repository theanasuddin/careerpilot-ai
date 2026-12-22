"""Rating a sample of jobs, and measuring the scores against the ratings."""

import random
import uuid
from typing import Any

import httpx
import pytest
import respx
from fastapi import FastAPI
from sqlalchemy import func, select, update

from careerpilot.core.config import Settings
from careerpilot.db.models import Job, JobRating
from careerpilot.jobs.ingest import ingest_board
from careerpilot.jobs.reading import read_ads
from careerpilot.matching.rating import ENOUGH, PER_EMPLOYER, SAMPLE, make_sample
from careerpilot.matching.upkeep import keep_scores_fresh
from tests.conftest import TokenFactory, auth
from tests.jobs_helpers import add_company, posting
from tests.matching_helpers import EMBEDDINGS, add_person, vectors_reply

pytestmark = [pytest.mark.db, pytest.mark.usefixtures("db")]

# Titles, what they ask for, and what this person would say about them.
KINDS = (
    ("Data Engineer", ["Python", "SQL", "Spark", "Airflow"], "strong"),
    ("Backend Developer", ["Java", "Python", "Docker"], "possible"),
    ("Account Executive", ["Fluent Finnish", "Salesforce"], "none"),
)
EMPLOYERS = 25


@pytest.fixture
def user_id() -> uuid.UUID:
    return uuid.uuid4()


@pytest.fixture
def headers(make_token: TokenFactory, user_id: uuid.UUID) -> dict[str, str]:
    return auth(make_token(user_id=user_id))


@pytest.fixture
async def jobs(app: FastAPI, settings: Settings, user_id: uuid.UUID) -> dict[int, str]:
    """Three jobs at each of 25 employers, with vectors and scores. Returns their titles."""
    async with app.state.sessionmaker() as session:
        for number in range(EMPLOYERS):
            company = await add_company(session, f"employer-{number}")
            await ingest_board(
                session,
                company,
                [
                    posting(
                        f"{number}-{position}",
                        title=title,
                        locations=["Helsinki, Finland"],
                        url=f"https://jobs.example.com/{number}/{position}",
                        description_html=f"<p>{title} at employer {number}, job {position}.</p>"
                        f"<h3>Requirements</h3><ul>{''.join(f'<li>{ask}</li>' for ask in asks)}"
                        "</ul>",
                    )
                    for position, (title, asks, _) in enumerate(KINDS)
                ],
            )
        await read_ads(session, limit=200)
        await add_person(session, user_id)
        with respx.mock:
            respx.post(url__startswith=EMBEDDINGS).mock(side_effect=vectors_reply)
            await keep_scores_fresh(session, settings, lambda: True)
        return {job_id: title for job_id, title in await session.execute(select(Job.id, Job.title))}


async def start(client: httpx.AsyncClient, headers: dict[str, str]) -> list[int]:
    said = await client.post("/ratings", headers=headers)
    assert said.status_code == 200, said.text
    return [job["job_id"] for job in said.json()["jobs"]]


@respx.mock
async def test_the_sample_mixes_good_and_bad_jobs(
    client: httpx.AsyncClient, headers: dict[str, str], jobs: dict[int, str]
) -> None:
    respx.post(url__startswith=EMBEDDINGS).mock(side_effect=vectors_reply)
    assert (await client.get("/ratings", headers=headers)).json() == {
        "jobs": [],
        "enough": ENOUGH,
    }
    sample = await start(client, headers)

    assert len(sample) == len(set(sample)) == SAMPLE
    titles = [jobs[job_id] for job_id in sample]
    assert min(titles.count(title) for title, _, _ in KINDS) >= 6
    assert (await client.get("/ratings", headers=headers)).json()["jobs"] == [
        {"job_id": job_id, "rating": None} for job_id in sample
    ]


@respx.mock
async def test_few_jobs_come_from_one_employer(
    app: FastAPI, settings: Settings, user_id: uuid.UUID, jobs: dict[int, str]
) -> None:
    respx.post(url__startswith=EMBEDDINGS).mock(return_value=httpx.Response(503))
    async with app.state.sessionmaker() as session:
        # Without the other model's vectors the rest still works.
        assert await make_sample(session, settings, user_id, random.Random(7)) == SAMPLE  # noqa: S311
        ids = sorted(await session.scalars(select(JobRating.job_id)))
    # The jobs of an employer have IDs next to each other.
    first = min(jobs)
    employers = [(job_id - first) // len(KINDS) for job_id in ids]
    assert max(employers.count(employer) for employer in employers) <= PER_EMPLOYER + 1


@respx.mock
async def test_few_employers_give_more_jobs_each(
    app: FastAPI, settings: Settings, user_id: uuid.UUID, jobs: dict[int, str]
) -> None:
    respx.post(url__startswith=EMBEDDINGS).mock(return_value=httpx.Response(503))
    async with app.state.sessionmaker() as session:
        kept = sorted(jobs)[: 15 * len(KINDS)]
        await session.execute(update(Job).where(Job.id.not_in(kept)).values(closed_at=func.now()))
        assert await make_sample(session, settings, user_id) == SAMPLE

        await session.execute(
            update(Job).where(Job.id.not_in(kept[:5])).values(closed_at=func.now())
        )
        assert await make_sample(session, settings, user_id) == 5


@respx.mock
async def test_ratings_measure_the_scores(
    client: httpx.AsyncClient, headers: dict[str, str], jobs: dict[int, str]
) -> None:
    respx.post(url__startswith=EMBEDDINGS).mock(side_effect=vectors_reply)
    opinions = {title: opinion for title, _, opinion in KINDS}
    sample = await start(client, headers)

    async def rate(job_id: int, rating: str | None) -> int:
        body: dict[str, Any] = {"rating": rating}
        said = await client.put(f"/ratings/{job_id}", json=body, headers=headers)
        return said.status_code

    for job_id in sample[: ENOUGH - 1]:
        assert await rate(job_id, opinions[jobs[job_id]]) == 204
    assert (await client.get("/ratings/report", headers=headers)).json() is None
    for job_id in sample[ENOUGH - 1 :]:
        assert await rate(job_id, opinions[jobs[job_id]]) == 204
    report = (await client.get("/ratings/report", headers=headers)).json()

    assert report["rated"] == SAMPLE
    ways = {way["name"]: way["quality"] for way in report["ways"]}
    assert list(ways) == [
        "score",
        "other_model",
        "without_meaning",
        "meaning",
        "other_meaning",
        "keywords",
    ]
    # This person and the scorer see it the same way.
    assert ways["score"]["top_strong"] == 10
    assert ways["score"]["ndcg"] == pytest.approx(1)
    assert ways["score"]["right_order"] == 1
    assert report["far_off"] == []

    # Now they say the opposite about one of the best.
    best = next(job_id for job_id in sample if jobs[job_id] == "Data Engineer")
    assert await rate(best, "none") == 204
    report = (await client.get("/ratings/report", headers=headers)).json()
    assert [found["job_id"] for found in report["far_off"]] == [best]
    assert report["ways"][0]["quality"]["right_order"] < 1

    # Taking a rating back leaves the job out.
    assert await rate(best, None) == 204
    assert (await client.get("/ratings/report", headers=headers)).json()["rated"] == SAMPLE - 1
    assert await rate(0, "strong") == 404
    assert await rate(best, "great") == 422

    assert (await client.delete("/ratings", headers=headers)).status_code == 204
    assert (await client.get("/ratings", headers=headers)).json()["jobs"] == []


async def test_without_scores_there_is_nothing_to_rate(
    client: httpx.AsyncClient, make_token: TokenFactory
) -> None:
    headers = auth(make_token())
    said = await client.post("/ratings", headers=headers)

    assert (said.status_code, said.json()["error"]["code"]) == (409, "no_profile")
    assert (await client.get("/ratings/report", headers=headers)).json() is None
