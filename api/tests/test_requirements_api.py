"""What each job asks for: read by the scheduler, compared with the profile, filtered on."""

import json
import uuid
from dataclasses import replace
from typing import Any

import httpx
import pytest
import respx
from fastapi import FastAPI
from sqlalchemy import func, select, update

from careerpilot.core.config import Settings
from careerpilot.db.models import Job, JobRequirements, Task
from careerpilot.jobs import reading, refresh
from careerpilot.jobs.ingest import ingest_board
from careerpilot.jobs.pasted import text_to_html
from careerpilot.jobs.reading import read_ads
from careerpilot.reading.requirements import READER_VERSION, read_requirements
from careerpilot.tasks.tick import TickSummary, run_tick
from tests.conftest import TokenFactory, auth
from tests.cv_helpers import CLOUDFLARE, GROQ, model_reply
from tests.jobs_helpers import add_company, posting
from tests.matching_helpers import EMBEDDINGS, vectors_reply

pytestmark = [pytest.mark.db, pytest.mark.usefixtures("db")]

ENGLISH = (
    "<h3>What you bring</h3><ul><li>3+ years with React and PostgreSQL</li>"
    "<li>Python, Go or similar</li><li>Fluent English</li></ul>"
    "<h3>Nice to have</h3><ul><li>Kafka</li><li>Finnish is a plus</li></ul>"
    "<h3>What we offer</h3><p>We cannot offer visa sponsorship for this role.</p>"
)
FINNISH = (
    "<p>Haemme tiimiimme ja asiakkaidemme avuksi kehittäjää, joka on innostunut datasta ja "
    "haluaa oppia. Meillä pääset myös kouluttautumaan ja työ on monipuolista.</p>"
    "<h3>Odotamme sinulta</h3><ul><li>Vahvaa Python-osaamista</li>"
    "<li>Sujuvaa suomen ja englannin kielen taitoa</li></ul>"
    "<h3>Eduksi katsotaan</h3><ul><li>Kokemus Azuresta</li></ul>"
)
IN_ENGLISH = {
    "summary": "Solita wants a data developer in Tampere.",
    "lines": [
        {"number": 1, "english": "Strong Python skills"},
        {"number": 2, "english": "Fluent Finnish and English"},
        {"number": 3, "english": "Experience with Azure"},
    ],
    "title": "Data developer",
}


@pytest.fixture
async def seeded(db: None, app: FastAPI, monkeypatch: pytest.MonkeyPatch) -> dict[str, int]:
    monkeypatch.setattr(refresh, "WATCHLIST", ())
    async with app.state.sessionmaker() as session:
        company = await add_company(
            session, "solita", next_fetch_at=func.now() + func.make_interval(1)
        )
        await ingest_board(
            session,
            company,
            [
                posting("1", title="Senior Full-stack Developer", description_html=ENGLISH),
                posting("2", title="Datakehittäjä", description_html=FINNISH),
            ],
        )
        await session.commit()
        return {title: job_id for title, job_id in await session.execute(select(Job.title, Job.id))}


async def tick(app: FastAPI, settings: Settings) -> TickSummary:
    respx.post(url__startswith=EMBEDDINGS).mock(side_effect=vectors_reply)
    return await run_tick(app.state.sessionmaker, settings=settings)


async def get(client: httpx.AsyncClient, token: str, path: str, **params: Any) -> Any:
    response = await client.get(path, params=params, headers=auth(token))
    assert response.status_code == 200, response.text
    return response.json()


@respx.mock
async def test_the_scheduler_reads_new_ads(
    app: FastAPI,
    settings: Settings,
    client: httpx.AsyncClient,
    make_token: TokenFactory,
    seeded: dict[str, int],
) -> None:
    respx.post(CLOUDFLARE).mock(return_value=model_reply(IN_ENGLISH))
    token = make_token()
    job_id = seeded["Senior Full-stack Developer"]
    before = await get(client, token, f"/jobs/{job_id}")
    assert (before["requirements"], before["finnish"], before["skills"]) == (None, None, [])

    assert (await tick(app, settings)).ads_read == 2
    assert (await tick(app, settings)).ads_read == 0

    job = await get(client, token, f"/jobs/{job_id}")
    assert (job["finnish"], job["seniority"], job["years"]) == ("plus", "senior", 3)
    asks = job["requirements"]
    assert [line["text"] for line in asks["must"]] == [
        "3+ years with React and PostgreSQL",
        "Python, Go or similar",
        "Fluent English",
    ]
    assert [line["any_of"] for line in asks["must"]] == [False, True, False]
    assert [skill["name"] for skill in asks["nice_skills"]] == ["Apache Kafka"]
    assert [(need["names"], need["need"]) for need in asks["languages"]] == [
        (["English"], "required"),
        (["Finnish"], "plus"),
    ]
    assert [condition["kind"] for condition in asks["conditions"]] == ["no_support"]
    assert job["compared"] is False


@respx.mock
async def test_the_last_day_to_apply(
    app: FastAPI,
    settings: Settings,
    client: httpx.AsyncClient,
    make_token: TokenFactory,
    seeded: dict[str, int],
) -> None:
    respx.post(CLOUDFLARE).mock(return_value=model_reply(IN_ENGLISH))
    job_id = seeded["Senior Full-stack Developer"]
    says_so = "Send your application by 31 January 2027."
    async with app.state.sessionmaker() as session:
        job = await session.get_one(Job, job_id)
        job.description_html = f"{ENGLISH}<p>{says_so}</p>"
        await session.commit()
    await tick(app, settings)

    token = make_token()
    job = await get(client, token, f"/jobs/{job_id}")
    assert (job["closes_on"], job["closing_text"]) == ("2027-01-31", says_so)
    listed = (await get(client, token, "/jobs"))["items"]
    assert {item["title"]: item["closes_on"] for item in listed} == {
        "Senior Full-stack Developer": "2027-01-31",
        "Datakehittäjä": None,
    }


@respx.mock
async def test_skills_are_compared_with_the_profile(
    app: FastAPI,
    settings: Settings,
    client: httpx.AsyncClient,
    make_token: TokenFactory,
    seeded: dict[str, int],
) -> None:
    respx.post(CLOUDFLARE).mock(return_value=model_reply(IN_ENGLISH))
    await tick(app, settings)
    token = make_token(uuid.uuid4())
    # Knowing Next.js means knowing React.
    await client.put("/profile/skills", json={"skills": ["Next.js", "Go"]}, headers=auth(token))
    await client.put(
        "/profile/languages",
        json={"languages": [{"code": "fi", "level": "a2"}]},
        headers=auth(token),
    )

    job = await get(client, token, f"/jobs/{seeded['Senior Full-stack Developer']}")

    have = {skill["name"]: skill["have"] for skill in job["requirements"]["must_skills"]}
    assert have["React"] and have["Go"]
    assert not have["PostgreSQL"] and not have["Python"]
    levels = {need["names"][0]: need["your_level"] for need in job["requirements"]["languages"]}
    assert levels == {"English": None, "Finnish": "a2"}
    assert job["compared"] is True


@respx.mock
async def test_the_finnish_filter(
    app: FastAPI,
    settings: Settings,
    client: httpx.AsyncClient,
    make_token: TokenFactory,
    seeded: dict[str, int],
) -> None:
    respx.post(CLOUDFLARE).mock(return_value=model_reply(IN_ENGLISH))
    await tick(app, settings)
    token = make_token()

    async def titles(*choices: str) -> list[str]:
        body = await get(client, token, "/jobs", finnish=list(choices))
        assert body["total"] == len(body["items"])
        return sorted(job["title"] for job in body["items"])

    assert await titles("needed") == ["Datakehittäjä"]
    assert await titles("plus") == ["Senior Full-stack Developer"]
    assert await titles("not_asked") == []
    assert len(await titles("needed", "plus")) == 2
    choices = (await get(client, token, "/jobs/filters"))["finnish"]
    assert {choice["value"]: choice["count"] for choice in choices} == {
        "not_asked": 0,
        "plus": 1,
        "needed": 1,
    }


@respx.mock
async def test_ads_in_other_languages_get_an_english_version(
    app: FastAPI,
    settings: Settings,
    client: httpx.AsyncClient,
    make_token: TokenFactory,
    seeded: dict[str, int],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    route = respx.post(CLOUDFLARE).mock(return_value=model_reply(IN_ENGLISH))
    await tick(app, settings)  # Reads the ads and queues the Finnish one.
    summary = await tick(app, settings)

    assert summary.done == 1
    asked = json.loads(route.calls.last.request.content)
    assert asked["model"] == "@cf/google/gemma-4-26b-a4b-it"
    question = asked["messages"][1]["content"]
    assert "\n1. Vahvaa Python-osaamista\n2. Sujuvaa" in question
    assert "\n3. Kokemus Azuresta\nAD:\n" in question
    job = await get(client, make_token(), f"/jobs/{seeded['Datakehittäjä']}")
    assert job["finnish"] == "required"
    assert job["english"] == {
        "title": "Data developer",
        "summary": "Solita wants a data developer in Tampere.",
        "made_by": "gemma-4-26b-a4b-it on Cloudflare",
    }
    asks = job["requirements"]
    assert [(line["text"], line["english"]) for line in asks["must"]] == [
        ("Vahvaa Python-osaamista", "Strong Python skills"),
        ("Sujuvaa suomen ja englannin kielen taitoa", "Fluent Finnish and English"),
    ]
    assert [line["english"] for line in asks["nice"]] == ["Experience with Azure"]
    english = await get(client, make_token(), f"/jobs/{seeded['Senior Full-stack Developer']}")
    assert english["english"] is None
    assert {line["english"] for line in english["requirements"]["must"]} == {None}

    # Newer rules read every ad again. The English version stays, as the ad is the same.
    async with app.state.sessionmaker() as session:
        await session.execute(update(Job).values(reader_version=0))
        await session.commit()
    assert (await tick(app, settings)).ads_read == 2
    assert (await tick(app, settings)).done == 0
    job = await get(client, make_token(), f"/jobs/{seeded['Datakehittäjä']}")
    assert job["english"]["title"] == "Data developer"

    # When they find other lines, the ad needs a new version.
    def fewer_lines(*args: Any) -> Any:
        found = read_requirements(*args)
        return replace(found, must=found.must[:1])

    monkeypatch.setattr(reading, "read_requirements", fewer_lines)
    async with app.state.sessionmaker() as session:
        await session.execute(update(Job).values(reader_version=0))
        await session.commit()
    assert (await tick(app, settings)).ads_read == 2
    assert (await tick(app, settings)).done == 1


@respx.mock
async def test_lines_the_model_left_out_stay_in_their_own_language(
    app: FastAPI,
    settings: Settings,
    client: httpx.AsyncClient,
    make_token: TokenFactory,
    seeded: dict[str, int],
) -> None:
    answer = {
        "summary": "Solita \u2013 a consultancy \u2013 wants a developer.",
        "lines": [
            {"number": 3, "english": "3. Experience with Azure"},  # It repeated our number.
            {"number": 1, "english": " "},
            {"number": 4, "english": "Something else"},
        ],
        "title": "",
    }
    respx.post(CLOUDFLARE).mock(return_value=model_reply(answer))
    await tick(app, settings)
    await tick(app, settings)

    job = await get(client, make_token(), f"/jobs/{seeded['Datakehittäjä']}")
    assert job["english"]["title"] == "Datakehittäjä"
    assert job["english"]["summary"] == "Solita, a consultancy, wants a developer."
    assert [line["english"] for line in job["requirements"]["must"]] == [None, None]
    assert [line["english"] for line in job["requirements"]["nice"]] == ["Experience with Azure"]


@respx.mock
async def test_busy_models_are_asked_again_later(
    app: FastAPI, settings: Settings, seeded: dict[str, int]
) -> None:
    busy = httpx.Response(429, headers={"retry-after": "3600"}, json={})
    respx.post(CLOUDFLARE).mock(return_value=busy)
    respx.post(GROQ).mock(return_value=busy)
    await tick(app, settings)
    summary = await tick(app, settings)

    assert (summary.retrying, summary.failed) == (1, 0)
    async with app.state.sessionmaker() as session:
        minutes = await session.scalar(
            select(func.extract("epoch", Task.run_after - func.now()) / 60)
        )
    assert 58 < minutes < 61


async def test_a_changed_ad_is_read_again(app: FastAPI, seeded: dict[str, int]) -> None:
    async with app.state.sessionmaker() as session:
        await read_ads(session)
        await session.commit()
        company = (await session.execute(select(refresh.Company))).scalar_one()
        await ingest_board(
            session,
            company,
            [
                posting(
                    "1",
                    title="Senior Full-stack Developer",
                    description_html=ENGLISH.replace("3+ years", "5+ years"),
                ),
                posting("2", title="Datakehittäjä", description_html=FINNISH),
            ],
        )
        await session.commit()
        assert await read_ads(session) == 1
        await session.commit()
        years = await session.scalar(
            select(JobRequirements.years).where(
                JobRequirements.job_id == seeded["Senior Full-stack Developer"]
            )
        )
    assert years == 5


async def test_one_odd_ad_does_not_stop_the_others(
    app: FastAPI, seeded: dict[str, int], monkeypatch: pytest.MonkeyPatch
) -> None:
    def fragile(title: str, html: str, *rest: Any) -> Any:
        if html and title == "Datakehittäjä":
            raise RuntimeError("odd ad")
        return read_requirements(title, html, *rest)

    monkeypatch.setattr(reading, "read_requirements", fragile)
    async with app.state.sessionmaker() as session:
        assert await read_ads(session) == 2
        await session.commit()
        versions = set(await session.scalars(select(Job.reader_version)))
    assert versions == {READER_VERSION}


# Pasted ads

PASTED = {
    "title": "Data Engineer",
    "company": "Nordic Freight",
    "location": "Vantaa, Finland",
    "url": "https://jobs.example.com/1",
    "text": (
        "About us\n\nWe move 12,000 parcels an hour and want to know where each of them is. The "
        "team works in Vantaa and we have a hybrid working model.\n\n"
        "What you bring\n\n5+ years of experience in data engineering\nStrong SQL and Python\n"
        "Fluent English. Finnish is a plus\n\nNice to have\n\nKafka\nTerraform"
    ),
}


async def paste(client: httpx.AsyncClient, token: str, **changes: Any) -> httpx.Response:
    return await client.post("/jobs/paste", json=PASTED | changes, headers=auth(token))


async def test_a_pasted_ad_is_read_at_once_and_stays_private(
    client: httpx.AsyncClient, make_token: TokenFactory
) -> None:
    mine, theirs = make_token(uuid.uuid4()), make_token(uuid.uuid4())

    response = await paste(client, mine)

    assert response.status_code == 200, response.text
    job = response.json()
    assert job["pasted"] is True
    assert job["company"] == {"id": None, "slug": None, "name": "Nordic Freight", "website": None}
    assert (job["countries"], job["cities"], job["work_mode"]) == (["FI"], ["Vantaa"], "hybrid")
    assert (job["finnish"], job["years"]) == ("plus", 5)
    assert [line["text"] for line in job["requirements"]["nice"]] == ["Kafka", "Terraform"]
    assert (await get(client, mine, "/jobs"))["total"] == 1
    assert (await get(client, mine, "/jobs", q="parcels"))["total"] == 1
    assert (await get(client, mine, "/jobs/filters"))["open_jobs"] == 1

    assert (await get(client, theirs, "/jobs"))["total"] == 0
    assert (await get(client, theirs, "/jobs/filters"))["open_jobs"] == 0
    hidden = await client.get(f"/jobs/{job['id']}", headers=auth(theirs))
    assert hidden.status_code == 404
    refused = await client.delete(f"/jobs/{job['id']}", headers=auth(theirs))
    assert refused.status_code == 404

    # The same ad again is the same job, for the same person.
    assert (await paste(client, mine)).json()["id"] == job["id"]
    assert (await paste(client, theirs)).json()["id"] != job["id"]

    gone = await client.delete(f"/jobs/{job['id']}", headers=auth(mine))
    assert gone.status_code == 204
    assert (await get(client, mine, "/jobs"))["total"] == 0


async def test_jobs_from_boards_cannot_be_deleted(
    client: httpx.AsyncClient, make_token: TokenFactory, seeded: dict[str, int]
) -> None:
    address = f"/jobs/{seeded['Datakehittäjä']}"
    assert (await client.delete(address, headers=auth(make_token()))).status_code == 404


async def test_formatting_from_the_clipboard_is_used_when_it_matches(
    client: httpx.AsyncClient, make_token: TokenFactory
) -> None:
    token = make_token(uuid.uuid4())
    items = "<li>Strong SQL and Python skills</li><li>A calm way of working</li>"
    html = (
        '<meta charset="utf-8"><b style="font-weight:normal;"><p>We run warehouses in five '
        "countries and need help with the data they make every day.</p>"
        f"<p><strong>Who you are</strong></p><ul>{items}</ul><script>alert(1)</script>"
        "<p>Send us your application by the end of January and tell us when you could start "
        "working with us in Vantaa.</p></b>"
    )
    text = (
        "We run warehouses in five countries and need help with the data they make every day.\n\n"
        "Who you are\n\nStrong SQL and Python skills\nA calm way of working\n\nSend us your "
        "application by the end of January and tell us when you could start working with us in "
        "Vantaa."
    )

    job = (await paste(client, token, text=text, html=html)).json()
    assert "<li>A calm way of working</li>" in job["description_html"]
    assert "script" not in job["description_html"]
    assert len(job["requirements"]["must"]) == 2

    # The person changed the text after pasting, so the formatted copy is out of date.
    for old in ("<p>Old</p>", f"<p>Old</p>{html * 3}"):
        edited = (await paste(client, token, text=PASTED["text"], html=old)).json()
        assert "Old" not in edited["description_html"]
        assert "parcels" in edited["description_html"]


async def test_pasted_ads_that_cannot_be_ads(
    client: httpx.AsyncClient, make_token: TokenFactory
) -> None:
    token = make_token(uuid.uuid4())

    short = await paste(client, token, text="Come work with us!")
    assert short.status_code == 422
    assert "too short" in short.json()["error"]["message"]
    assert [field["path"] for field in short.json()["error"]["fields"]] == ["text"]
    nameless = await paste(client, token, title="  ", company="")
    assert {field["path"] for field in nameless.json()["error"]["fields"]} == {"title", "company"}


async def test_added_jobs_are_limited_per_day(
    client: httpx.AsyncClient, make_token: TokenFactory
) -> None:
    token = make_token(uuid.uuid4())
    codes = [
        (await paste(client, token, title=f"Data Engineer {number}")).status_code
        for number in range(21)
    ]
    assert codes == [200] * 20 + [429]


def test_plain_text_without_blank_lines_still_has_sections() -> None:
    html = text_to_html(
        "What you bring\nStrong experience in SQL\nGood communication skills\n"
        "What we offer\nHealth insurance\nLunch"
    )
    assert html == (
        "<h3>What you bring</h3><ul><li>Strong experience in SQL</li>"
        "<li>Good communication skills</li></ul>"
        "<h3>What we offer</h3><ul><li>Health insurance</li><li>Lunch</li></ul>"
    )


def test_wrapped_lines_are_joined_and_text_is_escaped() -> None:
    html = text_to_html(
        "We build tools for\nengineers who like\nsmall & fast <things>.\n\n"
        "Requirements:\n- Python and\n  some patience\n- SQL"
    )
    assert html == (
        "<p>We build tools for engineers who like small &amp; fast &lt;things&gt;.</p>"
        "<h3>Requirements:</h3><ul><li>Python and some patience</li><li>SQL</li></ul>"
    )
