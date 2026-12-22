"""Scores in the jobs API: order, places, feedback, the breakdown and a model's words."""

import json
import uuid
from datetime import UTC, date, datetime, timedelta
from typing import Any

import httpx
import pytest
import respx
from fastapi import FastAPI
from sqlalchemy import func, select, update

from careerpilot.db.models import Job, JobRequirements, MatchExplanation, ModelCall
from careerpilot.db.usage import DAILY_LIMITS
from tests.conftest import TokenFactory, auth
from tests.matching_helpers import add_ads, add_person

pytestmark = [pytest.mark.db, pytest.mark.usefixtures("db")]

GROQ = "https://api.groq.com/openai/v1/chat/completions"
CLOUDFLARE_CHAT = (
    "https://api.cloudflare.com/client/v4/accounts/test-account/ai/v1/chat/completions"
)
ADS = (
    ("Data Engineer", ["Python", "SQL", "Spark", "Airflow"], "Helsinki, Finland"),
    ("Backend Developer", ["Java", "Kotlin", "Docker"], "Helsinki, Finland"),
    ("Account Executive", ["Fluent Finnish", "Salesforce"], "Helsinki, Finland"),
    ("Senior Data Engineer", ["Python", "SQL", "Spark", "dbt"], "Berlin, Germany"),
)


@pytest.fixture
def user_id() -> uuid.UUID:
    return uuid.uuid4()


@pytest.fixture
def headers(make_token: TokenFactory, user_id: uuid.UUID) -> dict[str, str]:
    return auth(make_token(user_id=user_id))


@pytest.fixture
async def jobs(app: FastAPI, user_id: uuid.UUID) -> dict[str, int]:
    """Four jobs and the person who looks at them."""
    async with app.state.sessionmaker() as session:
        ids = await add_ads(session, *ADS)
        await add_person(session, user_id)
    return {title: job_id for (title, _, _), job_id in zip(ADS, ids, strict=True)}


async def get(client: httpx.AsyncClient, headers: dict[str, str], path: str, **params: Any) -> Any:
    response = await client.get(path, params=params, headers=headers)
    assert response.status_code == 200, response.text
    return response.json()


def titles(body: dict[str, Any]) -> list[str]:
    return [item["title"] for item in body["items"]]


# Lists


async def test_the_best_match_comes_first(
    client: httpx.AsyncClient, headers: dict[str, str], jobs: dict[str, int]
) -> None:
    body = await get(client, headers, "/jobs")

    assert titles(body) == ["Data Engineer", "Backend Developer", "Account Executive"]
    assert (body["sort"], body["places"], body["scored"]) == ("fit", "mine", True)
    # The job in Berlin is there, but it isn't in their places.
    assert (body["total"], body["elsewhere"]) == (3, 1)
    scores = [item["match"]["score"] for item in body["items"]]
    assert scores == sorted(scores, reverse=True)
    best, _, sales = (item["match"] for item in body["items"])
    assert (best["strength"], best["limited_by"], best["note"]) == ("strong", None, None)
    assert best["in_my_places"] is True
    assert (sales["strength"], sales["limited_by"]) == ("weak", "role")
    assert sales["note"] == "Another line of work"


async def test_other_places_and_orders(
    client: httpx.AsyncClient, headers: dict[str, str], jobs: dict[str, int]
) -> None:
    everywhere = await get(client, headers, "/jobs", places="all")
    assert everywhere["total"] == 4
    assert everywhere["items"][-1]["match"]["in_my_places"] or everywhere["elsewhere"] == 1

    # Picking a country says more than the usual places do.
    berlin = await get(client, headers, "/jobs", country="DE")
    assert (titles(berlin), berlin["places"]) == (["Senior Data Engineer"], "all")
    assert (await get(client, headers, "/jobs", country="DE", places="mine"))["total"] == 0

    newest = await get(client, headers, "/jobs", sort="new")
    assert newest["sort"] == "new"
    searched = await get(client, headers, "/jobs", q="data engineer", places="all")
    assert searched["sort"] == "search"
    by_fit = await get(client, headers, "/jobs", q="data engineer", places="all", sort="fit")
    assert (by_fit["sort"], titles(by_fit)[0]) == ("fit", "Data Engineer")
    # There's nothing to be close to without words.
    assert (await get(client, headers, "/jobs", sort="search"))["sort"] == "fit"


async def test_filters_for_fit_and_kind_of_work(
    client: httpx.AsyncClient, headers: dict[str, str], jobs: dict[str, int]
) -> None:
    assert titles(await get(client, headers, "/jobs", fit="strong")) == ["Data Engineer"]
    assert titles(await get(client, headers, "/jobs", kind="business")) == ["Account Executive"]
    both = await get(client, headers, "/jobs", kind=["software", "data"])
    assert titles(both) == ["Data Engineer", "Backend Developer"]
    assert (await get(client, headers, "/jobs", fit=["strong", "weak"], kind="business"))[
        "total"
    ] == 1

    mine = await get(client, headers, "/jobs/filters")
    kinds = {facet["value"]: facet["count"] for facet in mine["kinds"]}
    fits = {facet["value"]: facet["count"] for facet in mine["fits"]}
    assert mine["places"] == "mine"
    assert (kinds["software"], kinds["data"], kinds["business"], kinds["design"]) == (1, 1, 1, 0)
    assert sum(fits.values()) == 3
    # People pick a country to look outside their places, so countries count every job.
    assert {facet["value"]: facet["count"] for facet in mine["countries"]} == {"FI": 3, "DE": 1}
    everywhere = await get(client, headers, "/jobs/filters", places="all")
    assert {facet["value"]: facet["count"] for facet in everywhere["kinds"]}["data"] == 2


async def test_without_a_profile_the_newest_come_first(
    client: httpx.AsyncClient, make_token: TokenFactory, jobs: dict[str, int]
) -> None:
    headers = auth(make_token())
    body = await get(client, headers, "/jobs", sort="fit", places="mine")

    assert (body["scored"], body["sort"], body["places"]) == (False, "new", "all")
    assert (body["total"], body["elsewhere"]) == (4, 0)
    assert {item["match"] for item in body["items"]} == {None}
    assert (await get(client, headers, "/jobs/filters"))["fits"] == []
    best = await get(client, headers, "/matches/best")
    assert (best["scored"], best["items"]) == (False, [])


async def test_everyone_has_their_own_scores(
    app: FastAPI, client: httpx.AsyncClient, make_token: TokenFactory, jobs: dict[str, int]
) -> None:
    seller = uuid.uuid4()
    async with app.state.sessionmaker() as session:
        await add_person(session, seller, job_titles=["Sales Manager"])
    body = await get(client, auth(make_token(user_id=seller)), "/jobs")

    assert titles(body)[-1] == "Backend Developer"


# Feedback


async def test_jobs_turned_down_disappear_until_asked_for(
    client: httpx.AsyncClient, headers: dict[str, str], jobs: dict[str, int]
) -> None:
    path = f"/jobs/{jobs['Backend Developer']}/feedback"
    said = await client.put(
        path, json={"verdict": "bad", "reasons": ["work", "level", "work"]}, headers=headers
    )
    assert said.json() == {"verdict": "bad", "reasons": ["work", "level"]}

    assert titles(await get(client, headers, "/jobs")) == ["Data Engineer", "Account Executive"]
    hidden = await get(client, headers, "/jobs", feedback="bad")
    assert titles(hidden) == ["Backend Developer"]
    assert hidden["items"][0]["feedback"] == "bad"
    job = await get(client, headers, f"/jobs/{jobs['Backend Developer']}")
    assert (job["feedback"], job["feedback_reasons"]) == ("bad", ["work", "level"])
    counts = (await get(client, headers, "/jobs/filters"))["feedback"]
    assert counts == [
        {"value": "good", "label": "Good match", "count": 0},
        {"value": "bad", "label": "Not for me", "count": 1},
    ]

    # Changing their mind drops the reasons.
    said = await client.put(path, json={"verdict": "good", "reasons": ["work"]}, headers=headers)
    assert said.json() == {"verdict": "good", "reasons": []}
    assert (await get(client, headers, "/jobs"))["total"] == 3
    assert (await client.delete(path, headers=headers)).status_code == 204
    assert (await get(client, headers, "/jobs", feedback="good"))["total"] == 0


async def test_feedback_needs_a_job_and_belongs_to_one_person(
    client: httpx.AsyncClient,
    make_token: TokenFactory,
    headers: dict[str, str],
    jobs: dict[str, int],
) -> None:
    bad = {"verdict": "bad"}
    assert (await client.put("/jobs/0/feedback", json=bad, headers=headers)).status_code == 404
    odd = await client.put(
        f"/jobs/{jobs['Data Engineer']}/feedback", json={"verdict": "meh"}, headers=headers
    )
    assert odd.status_code == 422

    # Someone who has never opened the app before this request.
    other = auth(make_token())
    path = f"/jobs/{jobs['Data Engineer']}/feedback"
    assert (await client.put(path, json=bad, headers=other)).status_code == 200
    assert (await get(client, headers, "/jobs"))["total"] == 3
    assert (await get(client, other, "/jobs"))["total"] == 3


async def test_the_best_matches(
    app: FastAPI, client: httpx.AsyncClient, headers: dict[str, str], user_id: uuid.UUID
) -> None:
    asks = ["Python", "SQL", "Spark"]
    async with app.state.sessionmaker() as session:
        ids = await add_ads(
            session,
            *((f"Data Engineer {place}", asks, "Helsinki, Finland") for place in "ABC"),
            ("Data Engineer Abroad", asks, "Berlin, Germany"),
        )
        await add_person(session, user_id)
    body = await get(client, headers, "/matches/best")

    # Two at most from one employer, and none outside their places.
    assert len(body["items"]) == 2
    assert (body["scored"], body["strong"], body["new_strong"]) == (True, 3, 3)
    assert "Abroad" not in "".join(titles(body))

    # Whatever they've said something about makes room for the next one.
    shown = [item["id"] for item in body["items"]]
    for job_id, verdict in zip(shown, ("good", "bad"), strict=True):
        await client.put(f"/jobs/{job_id}/feedback", json={"verdict": verdict}, headers=headers)
    body = await get(client, headers, "/matches/best")
    assert [item["id"] for item in body["items"]] == [
        job_id for job_id in ids[:3] if job_id not in shown
    ]
    assert body["strong"] == 2


async def test_ads_open_for_years_come_after_the_other_strong_ones(
    app: FastAPI, client: httpx.AsyncClient, headers: dict[str, str], user_id: uuid.UUID
) -> None:
    async with app.state.sessionmaker() as session:
        old, new, _ = await add_ads(
            session,
            ("Data Engineer", ["Python", "SQL", "Spark"], "Helsinki, Finland"),
            ("Data Engineer II", ["Python", "SQL", "Spark", "Terraform"], "Helsinki, Finland"),
            ("Backend Engineer", ["Java", "Go", "Python"], "Helsinki, Finland"),
        )
        years_ago = datetime.now(UTC) - timedelta(days=800)
        await session.execute(update(Job).where(Job.id == old).values(listed_at=years_ago))
        await session.commit()
        await add_person(session, user_id)

    body = await get(client, headers, "/matches/best")
    scores = {item["id"]: item["match"]["score"] for item in body["items"]}
    # Behind a strong match that fits a little less, but before one that's only possible.
    assert [item["id"] for item in body["items"]] == [new, old]
    assert scores[old] > scores[new] >= 75
    assert (body["strong"], body["long_open"]) == (2, 1)
    # The list of all jobs goes by fit alone.
    assert (await get(client, headers, "/jobs"))["items"][0]["id"] == old


async def test_ads_that_are_up_after_the_last_day_to_apply(
    app: FastAPI, client: httpx.AsyncClient, headers: dict[str, str], jobs: dict[str, int]
) -> None:
    async def last_day(day: date) -> list[str]:
        async with app.state.sessionmaker() as session:
            await session.execute(
                update(JobRequirements)
                .where(JobRequirements.job_id == jobs["Data Engineer"])
                .values(closes_on=day)
            )
            await session.commit()
        return titles(await get(client, headers, "/matches/best"))

    today = datetime.now(UTC).date()
    assert "Data Engineer" in await last_day(today)
    assert "Data Engineer" not in await last_day(today - timedelta(days=1))
    # Someone who looks for it can still find it.
    assert "Data Engineer" in titles(await get(client, headers, "/jobs"))


async def test_employers_to_skip_are_no_best_match(
    client: httpx.AsyncClient, headers: dict[str, str], jobs: dict[str, int]
) -> None:
    assert (await get(client, headers, "/matches/best"))["items"]
    await client.put("/me/preferences", json={"excluded_companies": ["Acme"]}, headers=headers)

    body = await get(client, headers, "/matches/best")
    assert (body["items"], body["strong"]) == ([], 0)


# The job page


async def test_the_page_of_a_job_explains_its_score(
    client: httpx.AsyncClient, headers: dict[str, str], jobs: dict[str, int]
) -> None:
    listed = (await get(client, headers, "/jobs"))["items"][0]
    job = await get(client, headers, f"/jobs/{jobs['Data Engineer']}")

    assert job["match"] == listed["match"]
    parts = {part["part"]: part for part in job["breakdown"]["parts"]}
    assert [part["weight"] for part in parts.values()] == [35, 20, 15, 15, 10, 5]
    assert sum(part["points"] for part in parts.values()) == job["breakdown"]["points"]
    assert parts["skills"]["text"] == "You meet all 4 of its skill requirements."
    assert parts["place"]["value"] == 1
    assert job["breakdown"]["limits"] == []
    line = job["requirements"]["must"][0]
    assert (line["text"], line["met"]) == ("Python", "yes")
    assert line["facts"] == [
        {
            "label": "Python",
            "met": "yes",
            "text": "Built pipelines in Python and Spark",
            "where": "Data Engineer, Some Company",
            "quoted": True,
        }
    ]

    sales = await get(client, headers, f"/jobs/{jobs['Account Executive']}")
    limits = sales["breakdown"]["limits"]
    assert [limit["name"] for limit in limits] == ["role", "language"]
    assert (limits[1]["cap"], limits[1]["text"]) == (40, "The job needs Finnish.")
    assert sales["match"]["score"] < sales["breakdown"]["points"]


async def test_the_page_without_a_profile(
    client: httpx.AsyncClient, make_token: TokenFactory, jobs: dict[str, int]
) -> None:
    job = await get(client, auth(make_token()), f"/jobs/{jobs['Data Engineer']}")

    assert (job["match"], job["breakdown"], job["explanation"]) == (None, None, None)
    assert job["requirements"]["must"][0]["met"] is None
    assert job["requirements"]["must"][0]["facts"] == []


# A model's words


def groq_says(answer: dict[str, Any]) -> httpx.Response:
    return httpx.Response(
        200,
        json={
            "choices": [{"message": {"content": json.dumps(answer)}}],
            "usage": {"prompt_tokens": 900, "completion_tokens": 200},
        },
    )


def numbered(request: httpx.Request, text: str) -> int:
    """The number of the first line in the question with this text."""
    question = json.loads(request.content)["messages"][1]["content"]
    line = next(line for line in question.splitlines() if text in line)
    return int(line.split(".")[0])


@respx.mock
async def test_a_model_explains_a_match_once(
    app: FastAPI, client: httpx.AsyncClient, headers: dict[str, str], jobs: dict[str, int]
) -> None:
    def reply(request: httpx.Request) -> httpx.Response:
        python = numbered(request, "Must have: Python")
        built = numbered(request, "Built pipelines in Python and Spark")
        basis = {"ad": [python], "they": "They want Python", "profile": [built]}
        good = basis | {"you": "You built pipelines in Python and Spark"}
        other = basis | {"you": "You built Spark pipelines"}
        made_up = basis | {"you": "You know Kafka"}
        return groq_says({"fits": [good, made_up, other], "gaps": [], "lead_with": [good]})

    groq = respx.post(GROQ).mock(side_effect=reply)
    path = f"/jobs/{jobs['Data Engineer']}"
    said = await client.post(f"{path}/explanation", headers=headers)

    assert said.status_code == 200, said.text
    body = said.json()
    assert body["made_by"] == "gpt-oss-120b on Groq"
    # The point about Kafka rests on lines that don't mention it.
    assert [(point["kind"], point["you"]) for point in body["points"]] == [
        ("fit", "You built pipelines in Python and Spark."),
        ("fit", "You built Spark pipelines."),
        ("lead", "You built pipelines in Python and Spark."),
    ]
    assert body["points"][0]["they"] == "They want Python."
    assert body["points"][0]["ad"] == [{"text": "Python", "where": "Must have"}]
    # The page has it from now on, and asking again doesn't ask the model again.
    assert (await get(client, headers, path))["explanation"] == body
    assert (await client.post(f"{path}/explanation", headers=headers)).json() == body
    assert groq.call_count == 1

    # New words on the profile make it old.
    await client.put("/profile/skills", json={"skills": ["Python"]}, headers=headers)
    assert (await get(client, headers, path))["explanation"] is None


@respx.mock
async def test_answers_that_do_not_hold_up_are_not_kept(
    app: FastAPI, client: httpx.AsyncClient, headers: dict[str, str], jobs: dict[str, int]
) -> None:
    made_up = {"ad": [1], "they": "They hire.", "profile": [1], "you": "You know Kafka."}
    wrong = groq_says({"fits": [made_up], "gaps": [], "lead_with": []})
    groq = respx.post(GROQ).mock(return_value=wrong)
    cloudflare = respx.post(CLOUDFLARE_CHAT).mock(return_value=wrong)
    said = await client.post(f"/jobs/{jobs['Data Engineer']}/explanation", headers=headers)

    assert (said.status_code, said.json()["error"]["code"]) == (502, "nothing_held_up")
    # A second model got a chance, and then we stop.
    assert (groq.call_count, cloudflare.call_count) == (2, 0)
    async with app.state.sessionmaker() as session:
        assert await session.scalar(select(func.count()).select_from(MatchExplanation)) == 0


@respx.mock
async def test_a_second_model_steps_in_when_little_holds_up(
    client: httpx.AsyncClient, headers: dict[str, str], jobs: dict[str, int]
) -> None:
    def fits(*sentences: str) -> httpx.Response:
        basis = {"ad": [1], "they": "They have an opening.", "profile": [2]}
        points = [basis | {"you": sentence} for sentence in sentences]
        return groq_says({"fits": points, "gaps": [], "lead_with": []})

    groq = respx.post(GROQ)
    groq.side_effect = [
        fits("You built Spark pipelines.", "You know Kafka."),
        fits("You built pipelines in Python.", "You built pipelines in Spark."),
    ]
    said = await client.post(f"/jobs/{jobs['Data Engineer']}/explanation", headers=headers)

    body = said.json()
    assert said.status_code == 200, body
    assert body["made_by"] == "qwen3.8-27b on Groq"
    assert [point["you"] for point in body["points"]] == [
        "You built pipelines in Python.",
        "You built pipelines in Spark.",
    ]

    # When the second one is busy, what the first one said is better than nothing.
    groq.side_effect = [fits("You built Spark pipelines.", "You know Kafka."), httpx.Response(503)]
    respx.post(CLOUDFLARE_CHAT).mock(return_value=httpx.Response(503))
    said = await client.post(f"/jobs/{jobs['Backend Developer']}/explanation", headers=headers)
    assert said.status_code == 200, said.text
    assert said.json()["made_by"] == "gpt-oss-120b on Groq"
    assert len(said.json()["points"]) == 1


@respx.mock
async def test_busy_models_do_not_use_up_the_day(
    app: FastAPI, client: httpx.AsyncClient, headers: dict[str, str], jobs: dict[str, int]
) -> None:
    respx.post(GROQ).mock(return_value=httpx.Response(503))
    respx.post(CLOUDFLARE_CHAT).mock(return_value=httpx.Response(503))
    path = f"/jobs/{jobs['Data Engineer']}/explanation"
    for _ in range(DAILY_LIMITS["explain_match"] + 1):
        said = await client.post(path, headers=headers)
        assert (said.status_code, said.json()["error"]["code"]) == (503, "models_busy")
    async with app.state.sessionmaker() as session:
        # After the first round the models are left alone for a while.
        assert await session.scalar(select(func.count()).select_from(ModelCall)) == 3


@respx.mock
async def test_explanations_have_a_daily_limit(
    client: httpx.AsyncClient, headers: dict[str, str], jobs: dict[str, int]
) -> None:
    nothing = groq_says({"fits": [], "gaps": [], "lead_with": []})
    respx.post(GROQ).mock(return_value=nothing)
    respx.post(CLOUDFLARE_CHAT).mock(return_value=nothing)
    path = f"/jobs/{jobs['Data Engineer']}/explanation"
    codes = [
        (await client.post(path, headers=headers)).status_code
        for _ in range(DAILY_LIMITS["explain_match"] + 1)
    ]

    assert codes == [502] * DAILY_LIMITS["explain_match"] + [429]


async def test_explanations_need_a_profile_and_a_read_ad(
    app: FastAPI,
    client: httpx.AsyncClient,
    make_token: TokenFactory,
    headers: dict[str, str],
    jobs: dict[str, int],
) -> None:
    path = f"/jobs/{jobs['Data Engineer']}/explanation"
    nobody = await client.post(path, headers=auth(make_token()))
    assert (nobody.status_code, nobody.json()["error"]["code"]) == (409, "no_profile")
    assert (await client.post("/jobs/0/explanation", headers=headers)).status_code == 404
    async with app.state.sessionmaker() as session:
        found = await session.get(JobRequirements, jobs["Data Engineer"])
        await session.delete(found)
        await session.commit()
    unread = await client.post(path, headers=headers)
    assert (unread.status_code, unread.json()["error"]["code"]) == (409, "not_read")


# Settings


async def test_weights_and_limits_change_the_scores(
    client: httpx.AsyncClient, headers: dict[str, str], jobs: dict[str, int]
) -> None:
    before = await get(client, headers, f"/jobs/{jobs['Account Executive']}")
    scoring = (await get(client, headers, "/me"))["scoring"]
    assert scoring["weights"] == scoring["usual_weights"]
    assert scoring["only_my_places"] is True

    place_only = dict.fromkeys(scoring["weights"], 0) | {"place": 20}
    body = {**scoring, "weights": place_only, "limit_language": False, "limit_role": False}
    del body["usual_weights"]
    saved = await client.put("/me/scoring", json=body, headers=headers)
    assert saved.status_code == 200, saved.text
    assert saved.json()["weights"] == place_only

    after = await get(client, headers, f"/jobs/{jobs['Account Executive']}")
    assert before["match"]["score"] < 40
    assert (after["match"]["score"], after["breakdown"]["limits"]) == (100, [])
    # Saving what they look for leaves this alone.
    await client.put("/me/preferences", json={"job_titles": ["Data Engineer"]}, headers=headers)
    assert (await get(client, headers, "/me"))["scoring"]["weights"] == place_only


async def test_jobs_everywhere_can_be_the_usual_choice(
    client: httpx.AsyncClient, headers: dict[str, str], jobs: dict[str, int]
) -> None:
    scoring = (await get(client, headers, "/me"))["scoring"]
    del scoring["usual_weights"]
    await client.put("/me/scoring", json={**scoring, "only_my_places": False}, headers=headers)

    body = await get(client, headers, "/jobs")
    assert (body["places"], body["total"]) == ("all", 4)
    assert (await get(client, headers, "/jobs/filters"))["places"] == "all"


async def test_something_has_to_count(
    client: httpx.AsyncClient, headers: dict[str, str], jobs: dict[str, int]
) -> None:
    scoring = (await get(client, headers, "/me"))["scoring"]
    body = {**scoring, "weights": dict.fromkeys(scoring["weights"], 0)}
    said = await client.put("/me/scoring", json=body, headers=headers)

    assert said.status_code == 422
    assert said.json()["error"]["fields"][0]["message"] == "At least one part has to count"
