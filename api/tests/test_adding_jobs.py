"""Adding a job: from a link to any site, from a text, or from a page in someone's own browser."""

import json
import uuid
from collections.abc import AsyncIterator, Iterator
from datetime import date, timedelta
from typing import Any

import httpx
import pytest
import respx
from fastapi import FastAPI
from sqlalchemy import delete, select, update

from landswell.ads.files import MOST_FILES
from landswell.api.adding import MOST_BYTES, open_outside
from landswell.core import outside
from landswell.core.outside import Outside
from landswell.db.models import Job, ModelCall
from landswell.db.usage import DAILY_LIMITS
from landswell.jobs import employers
from landswell.jobs.finding import link_in
from landswell.jobs.reading import read_ads
from landswell.sources.text import html_to_text
from tests.ads_helpers import AD, COMPANY, TITLE, URL, data, page
from tests.conftest import TokenFactory, auth
from tests.cv_helpers import CLOUDFLARE, GROQ, model_reply
from tests.files_helpers import JPEG, PNG, printed, scan_of, web_archive
from tests.jobs_helpers import an_ad
from tests.sources_fixtures import greenhouse_job
from tests.web_helpers import Site, Sites, sends_to

pytestmark = [pytest.mark.db, pytest.mark.usefixtures("db")]

HEADER = f"<h1>{TITLE}</h1><p>{COMPANY}</p><p>Tampere, Finland</p>"
ASHBY = "https://jobs.ashbyhq.com/acme/0a1b2c3d-1111-2222-3333-444455556666"


class Person:
    def __init__(self, client: httpx.AsyncClient, token: str) -> None:
        self._client, self._headers = client, auth(token)

    async def ask(self, method: str, path: str, status: int = 200, **body: Any) -> Any:
        response = await self._client.request(
            method, path, json=body or None, headers=self._headers
        )
        assert response.status_code == status, response.text
        return response.json() if response.content else None

    async def look(self, text: str, **more: Any) -> dict[str, Any]:
        return await self.ask("POST", "/jobs/look", text=text, **more)

    async def show(self, *files: bytes, status: int = 200) -> dict[str, Any]:
        response = await self._client.post(
            "/jobs/look/files",
            files=[("files", (f"{number}.bin", data)) for number, data in enumerate(files)],
            headers=self._headers,
        )
        assert response.status_code == status, response.text
        return response.json()

    async def add(self, looked: dict[str, Any], **changes: Any) -> dict[str, Any]:
        """As the web app does it: with what was found, and what the person made of it."""
        found = looked["ad"]
        facts = {
            name: found[name]
            for name in (
                "title", "company", "location", "work_mode", "employment_type", "published_on",
                "closes_on", "salary", "contacts", "html",
            )
        }  # fmt: skip
        return await self.ask("POST", "/jobs", **{**facts, "url": looked["url"], **changes})


@pytest.fixture
def web(app: FastAPI) -> Sites:
    """Every site that these tests can reach."""
    sites = Sites({URL: page(HEADER + AD, title=f"{TITLE} | {COMPANY}")})

    async def ours() -> AsyncIterator[Outside]:
        async with Outside(sites) as it:
            yield it

    outside._RULES.clear()
    app.dependency_overrides[open_outside] = ours
    return sites


@pytest.fixture
def mira(client: httpx.AsyncClient, make_token: TokenFactory, web: Sites) -> Person:
    return Person(client, make_token(uuid.uuid4()))


@pytest.fixture
def other(client: httpx.AsyncClient, make_token: TokenFactory, web: Sites) -> Person:
    return Person(client, make_token(uuid.uuid4()))


@pytest.fixture
def boards() -> Iterator[respx.MockRouter]:
    """Job boards with an API that we read. Everything else is one of the sites."""
    with respx.mock(assert_all_called=False) as net:
        net.route(url__regex=r"https?://(?!api\.|boards-api\.)").pass_through()
        yield net


# A look


@pytest.mark.parametrize(
    ("text", "link"),
    [
        ("https://jobs.example.fi/ad/1?utm=x", "https://jobs.example.fi/ad/1?utm=x"),
        ("  jobs.example.fi/ad/1 \n", "jobs.example.fi/ad/1"),
        ("www.example.fi", "www.example.fi"),
        # What a phone shares
        ("Backend Developer\nhttps://example.fi/ad/1", "https://example.fi/ad/1"),
        ("Look at this: https://example.fi/ad/1.", "https://example.fi/ad/1"),
        ("Two jobs: https://example.fi/1 https://example.fi/2", None),
        ("neea@example.fi", None),
        ("Backend developer in Tampere", None),
        (f"{'We build software for harbours. ' * 10} Apply at https://example.fi/ad/1", None),
    ],
)
def test_links_in_what_people_paste(text: str, link: str | None) -> None:
    assert link_in(text) == link


async def test_a_job_from_a_link(mira: Person, web: Sites) -> None:
    looked = await mira.look(URL)
    ad = looked["ad"]
    assert (looked["job"], looked["url"], looked["why"], looked["jobs"]) == (None, URL, None, [])
    assert (ad["title"], ad["company"], ad["location"]) == (TITLE, COMPANY, "Tampere, Finland")
    assert (ad["work_mode"], ad["closes_on"], ad["closed"]) == ("hybrid", "2027-01-17", False)
    assert ad["closing_text"] == "Send your application by 17 January 2027."
    assert ad["salary"] == "€4,500 to €5,800 a month"
    assert ad["salary_text"].startswith("The salary is €4,500")
    neea = {
        "name": "Neea Turunen", "role": "Engineering Manager", "email": None,
        "phone": "+358 40 123 4567",
    }  # fmt: skip
    assert ad["contacts"] == [neea]
    # A look stores nothing.
    assert (await mira.ask("GET", "/jobs"))["total"] == 0

    job = await mira.add(looked)
    assert job["mine"] and job["url"] == URL
    assert job["company"] == {"id": None, "slug": None, "name": COMPANY, "website": None}
    assert (job["title"], job["countries"], job["cities"]) == (TITLE, ["FI"], ["Tampere"])
    assert (job["salary"], job["closes_on"]) == ("€4,500 to €5,800 a month", "2027-01-17")
    assert job["closing_text"] == ad["closing_text"] and job["salary_text"] == ad["salary_text"]
    assert job["contacts"] == [neea]
    assert "At least three years" in job["requirements"]["must"][0]["text"]

    # From now on the link leads to the job itself, and nobody opens the page again.
    web.asked.clear()
    again = await mira.look(f"{URL}?utm_source=news#apply")
    assert (again["ad"], again["job"]["id"], web.asked) == (None, job["id"], [])


async def test_a_job_from_a_text(mira: Person) -> None:
    text = f"{TITLE}\n{COMPANY}\nTampere, Finland\n\n" + "\n".join(
        [
            "We make software for harbours and look for someone who builds services in Python "
            "and PostgreSQL. We work in small teams, and everyone looks after what they build.",
            "",
            "What you bring",
            "- 3 years of experience with Python",
            "- Good written English",
        ]
    )
    looked = await mira.look(text)
    ad = looked["ad"]
    # The second line could just as well be a department, so they're asked for the employer.
    assert (ad["title"], ad["company"], ad["location"]) == (TITLE, None, "Tampere, Finland")
    assert (looked["url"], ad["salary"], ad["closes_on"], ad["contacts"]) == (None, None, None, [])
    await mira.ask("POST", "/jobs", 422, title=TITLE, company=None, html=ad["html"])
    job = await mira.add(looked, company=COMPANY)
    assert (job["url"], job["years"]) == (None, 3)
    # Someone who pastes it once more hears that it's probably here.
    again = await mira.look(f"{text}\n\nAbout {COMPANY}\n\n{COMPANY} is from Tampere.")
    assert again["ad"] and again["job"]["id"] == job["id"]


async def test_the_formatting_of_a_copy(mira: Person) -> None:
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
    looked = await mira.look(text, html=html)
    assert "<li>A calm way of working</li>" in looked["ad"]["html"]
    job = await mira.add(looked, title="Data Engineer", company="Nordic Freight")
    assert "script" not in job["description_html"] and len(job["requirements"]["must"]) == 2


@pytest.mark.parametrize(
    ("site", "why", "words"),
    [
        (Site("No", 403), "refused", "doesn't let Landswell read"),
        (Site("Gone", 404), "gone", "no such page any more"),
        ("<html><body><div id='root'></div></body></html>", "empty", "only shows its ads in a"),
        (sends_to("https://example.fi:8080/admin"), "not_public", "a page that we can't open"),
        (page("<h1>Our values</h1>" + "<p>We like boats and the sea.</p>" * 40), "other", "don't"),
    ],
)
async def test_why_a_link_brings_no_ad(
    mira: Person, web: Sites, site: Site | str, why: str, words: str
) -> None:
    web.pages[URL] = Site(site) if isinstance(site, str) else site
    looked = await mira.look(URL)
    assert (looked["ad"], looked["job"], looked["why"]) == (None, None, why)
    assert words in looked["said"]
    # The link isn't lost while they paste the text.
    assert looked["url"] == URL


async def test_a_list_of_jobs(mira: Person, web: Sites) -> None:
    jobs = "".join(
        f'<li><a href="/ad/{number}-developer">Developer {number}</a></li>'
        for number in range(1000, 1005)
    )
    web.pages["https://jobs.example.fi/jobs"] = Site(
        page(f"<h1>Open jobs</h1><ul>{jobs}</ul>", around=False)
    )
    looked = await mira.look("jobs.example.fi/jobs")
    assert looked["why"] == "list" and "Which one do you mean?" in looked["said"]
    assert looked["jobs"][0] == {
        "title": "Developer 1000", "url": "https://jobs.example.fi/ad/1000-developer"
    }  # fmt: skip


async def test_a_list_that_has_the_whole_ads(mira: Person, web: Sites) -> None:
    """On some sites a job's own page only fills itself in a browser."""
    listed, other = "https://jobs.example.fi/jobs", "https://jobs.example.fi/ad/2"
    cards = "<p>Tester, Oulu, part-time, 2,000 euros a month. Apply by 2 January 2027.</p>"
    web.pages[listed] = Site(
        page(f"<h1>Open jobs</h1>{cards}", head=data(url=URL) + data(url=other, title="Designer"))
    )
    web.pages[URL] = web.pages[other] = Site(page('<div id="root"></div>', around=False))
    looked = await mira.look(listed)
    assert [job["url"] for job in looked["jobs"]] == [URL, other]
    # Without the list there's nothing to be had.
    assert (await mira.look(URL))["why"] == "empty"
    looked = await mira.look(URL, listed_on=listed)
    assert (looked["why"], looked["url"]) == (None, URL)
    ad = looked["ad"]
    assert (ad["title"], ad["company"], ad["location"]) == (TITLE, COMPANY, "Tampere, Finland")
    # The other cards on the page say nothing about this job.
    assert (ad["employment_type"], ad["closes_on"]) == ("full_time", "2027-01-17")
    assert ad["salary"].startswith("€4,500")
    # A list that's gone, or that never had this job, changes nothing.
    for elsewhere in ("https://jobs.example.fi/nothing", URL):
        looked = await mira.look(URL, listed_on=elsewhere)
        assert (looked["ad"], looked["why"]) == (None, "empty")


async def test_sites_that_do_not_want_programs(mira: Person, web: Sites) -> None:
    link = "https://www.linkedin.com/jobs/view/123"
    looked = await mira.look(link)
    assert (looked["why"], looked["url"], web.asked) == ("by_hand", link, [])
    assert "LinkedIn" in looked["said"] and "paste it here" in looked["said"]
    # What their own browser shows them is fine.
    html = page(HEADER + AD, around=False)
    looked = await mira.ask("POST", "/jobs/look/page", url=link, html=html)
    assert (looked["ad"]["title"], looked["url"]) == (TITLE, link)
    assert web.asked == []


async def test_a_link_that_says_where_the_click_came_from(mira: Person, web: Sites) -> None:
    link = f"{URL}?utm_campaign={'a' * 2_100}"
    web.pages[link] = web.pages[URL]
    looked = await mira.look(link)
    assert looked["url"] == URL
    assert (await mira.add(looked))["url"] == URL
    # Some have to be that long.
    link = f"{URL}?id={'a' * 2_100}"
    web.pages[link] = web.pages[URL]
    looked = await mira.look(link)
    assert (looked["url"], looked["ad"]["title"]) == (None, TITLE)
    problem = await mira.ask("PUT", "/jobs/1", 422, title=TITLE, company=COMPANY, url=link)
    assert [field["path"] for field in problem["error"]["fields"]] == ["url"]


async def test_a_job_that_is_closed(mira: Person, web: Sites) -> None:
    web.pages[URL] = Site(page(f"<p>This job is no longer open.</p>{HEADER}{AD}"))
    looked = await mira.look(URL)
    assert looked["ad"]["closed"] and looked["ad"]["title"] == TITLE


async def test_so_many_links_a_day(
    mira: Person, web: Sites, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setitem(DAILY_LIMITS, "open_link", 2)
    for _ in range(2):
        await mira.look(URL)
    refused = (await mira.ask("POST", "/jobs/look", 429, text=URL))["error"]
    assert refused["code"] == "daily_limit" and "paste the text" in refused["message"]
    # Texts cost nothing.
    assert (await mira.look("Come work with us!"))["why"] == "too_short"


# Files


async def test_an_ad_in_a_file(mira: Person, web: Sites) -> None:
    looked = await mira.show(printed("printed"))
    ad = looked["ad"]
    assert (ad["title"], looked["url"], looked["copied_by"]) == (TITLE, URL, None)
    assert ad["salary"] == "€4,500 to €5,800 a month"
    assert "<li>Look after them in production with the rest of the team</li>" in ad["html"]
    # The page it was printed from isn't opened again.
    assert web.asked == []

    job = await mira.add(looked, company=COMPANY)
    # Printed once more, it's a job that we know.
    looked = await mira.show(printed("printed"))
    assert (looked["job"]["id"], looked["ad"]) == (job["id"], None)

    looked = await mira.show(web_archive(page(HEADER + AD), f"{URL}/apply"))
    assert (looked["ad"]["company"], looked["url"]) == (COMPANY, f"{URL}/apply")
    assert looked["job"]["id"] == job["id"]


async def test_a_link_to_a_file(mira: Person, web: Sites) -> None:
    """Some employers have their ads as a PDF."""
    pdf, address = printed("printed"), "https://hiiskunta.example/avoimet/backend.pdf"
    for content, kind in ((pdf, "application/pdf"), (pdf, "application/octet-stream")):
        web.pages[address] = Site(content, headers={"Content-Type": kind})
        looked = await mira.look(address)
        assert (looked["ad"]["title"], looked["ad"]["company"]) == (TITLE, COMPANY)
        assert looked["url"] == address
    web.pages[address] = Site(scan_of(pdf), headers={"Content-Type": "application/pdf"})
    looked = await mira.look(address)
    assert (looked["ad"], looked["why"]) == (None, "unreadable")
    assert looked["said"].endswith("Save it and add the file.")
    web.pages[address] = Site(b"\0\1\2", headers={"Content-Type": "video/mp4"})
    assert (await mira.look(address))["said"].startswith("We can read PDF and Word files")


async def test_files_without_an_ad(mira: Person) -> None:
    looked = await mira.show(b"\xd0\xcf\x11\xe0 an old Word file")
    assert (looked["why"], looked["ad"], looked["job"]) == ("unreadable", None, None)
    assert "Save it as .docx" in looked["said"]
    assert (await mira.show(b"Come work with us!"))["why"] == "too_short"
    large = (await mira.show(PNG, bytes(MOST_BYTES), status=422))["error"]
    assert large["code"] == "file_too_large"
    await mira.show(*[PNG] * (MOST_FILES + 1), status=422)


SEEN = f"Job title: {TITLE}\nCompany: {COMPANY}\nLocation: Tampere\n\n{html_to_text(AD)}"


async def test_an_ad_in_pictures(mira: Person, boards: respx.MockRouter) -> None:
    gemma = boards.post(CLOUDFLARE).mock(return_value=model_reply(SEEN))
    looked = await mira.show(PNG, JPEG)
    ad = looked["ad"]
    assert looked["copied_by"] == "gemma-4-26b-a4b-it on Cloudflare"
    assert (ad["title"], ad["company"], ad["location"]) == (TITLE, COMPANY, "Tampere")
    assert ad["html"].startswith("<p>Kaarnavene Labs builds software")
    [*pictures, words] = json.loads(gemma.calls[0].request.content)["messages"][1]["content"]
    kinds = [part["image_url"]["url"].partition(";")[0] for part in pictures]
    assert kinds == ["data:image/png", "data:image/jpeg"]
    assert words == {"type": "text", "text": "Copy this ad. It's in 2 pieces."}

    # A scan is a picture too, and its pages go there in pieces.
    assert (await mira.show(scan_of(printed("two_columns"))))["ad"]["title"] == TITLE
    assert len(json.loads(gemma.calls[1].request.content)["messages"][1]["content"]) == 3 + 1


@pytest.mark.parametrize(
    ("answer", "why"), [("NO AD", "other"), ("Backend Developer, Tampere", "too_short")]
)
async def test_pictures_without_an_ad(
    mira: Person, boards: respx.MockRouter, answer: str, why: str
) -> None:
    boards.post(CLOUDFLARE).mock(return_value=model_reply(answer))
    looked = await mira.show(PNG)
    assert (looked["why"], looked["ad"], looked["copied_by"]) == (why, None, None)
    assert "picture" in looked["said"]


async def test_so_many_pictures_a_day(
    app: FastAPI, mira: Person, boards: respx.MockRouter, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setitem(DAILY_LIMITS, "read_picture", 1)
    gemma = boards.post(CLOUDFLARE).respond(500)
    qwen = boards.post(GROQ).respond(500)
    looked = await mira.show(PNG)
    assert looked["why"] == "busy" and "paste it" in looked["said"]
    assert (gemma.call_count, qwen.call_count) == (1, 1)
    # Nothing came of it, so it doesn't count.
    async with app.state.sessionmaker() as session:
        await session.execute(delete(ModelCall))
        await session.commit()
    gemma.mock(return_value=model_reply(SEEN))
    assert (await mira.show(PNG))["ad"]
    refused = (await mira.show(PNG, status=429))["error"]
    assert refused["code"] == "daily_limit" and "paste the text" in refused["message"]
    # What has words in it costs nothing.
    assert (await mira.show(printed("printed")))["ad"]


# Boards that we can read


async def test_a_job_on_a_board(
    mira: Person, other: Person, web: Sites, boards: respx.MockRouter
) -> None:
    boards.get("https://boards-api.greenhouse.io/v1/boards/acme/jobs?content=true").respond(
        json={
            "jobs": [
                greenhouse_job(55, location={"name": "Austin, TX"}, company_name="Acme Robotics"),
                greenhouse_job(56, title="Designer", location={"name": "Remote, US"}),
            ]
        }
    )
    looked = await mira.look("https://job-boards.greenhouse.io/acme/jobs/55?gh_src=linkedin")
    job = looked["job"]
    assert (looked["ad"], job["title"], job["mine"]) == (None, "Senior Data Engineer", False)
    assert job["company"]["name"] == "Acme Robotics" and job["company"]["slug"] == "greenhouse-acme"
    assert job["location_scope"] == "outside" and job["skills"]
    # The rest of the board is only kept where it's open to people in Europe.
    assert (await mira.ask("GET", "/jobs"))["total"] == 1
    again = await other.look("https://boards.greenhouse.io/acme/jobs/55")
    assert again["job"]["id"] == job["id"]

    # Many employers show their board on a page of their own.
    own = "https://www.acme.example/careers/job?gh_jid=55"
    web.pages[own] = Site(
        '<script src="https://boards.greenhouse.io/embed/job_board/js?for=acme"></script>'
        '<div id="grnhse_app"></div>'
    )
    assert (await mira.look(own))["job"]["id"] == job["id"]
    assert web.asked[-1] == own


async def test_a_job_that_left_its_board(
    mira: Person, web: Sites, boards: respx.MockRouter
) -> None:
    boards.get("https://api.ashbyhq.com/posting-api/job-board/acme").respond(json={"jobs": []})
    looked = await mira.look(ASHBY)
    assert (looked["why"], looked["job"], web.asked) == ("gone", None, [])


@pytest.mark.parametrize("reason", ["no such board", "down", "too many"])
async def test_one_job_of_a_board_that_does_not_come_in(
    mira: Person,
    web: Sites,
    boards: respx.MockRouter,
    monkeypatch: pytest.MonkeyPatch,
    reason: str,
) -> None:
    """Then its page is one like any other."""
    status = {"no such board": 404, "down": 503}.get(reason, 200)
    number = ASHBY.rpartition("/")[2]
    jobs = [{"id": number, "title": TITLE, "jobUrl": ASHBY, "descriptionHtml": AD}] * 2
    boards.get("https://api.ashbyhq.com/posting-api/job-board/acme").respond(
        status, json={"jobs": jobs}
    )
    monkeypatch.setattr(employers, "MOST_JOBS", 0)
    web.pages[ASHBY] = Site(page(HEADER + AD, around=False))
    looked = await mira.look(ASHBY)
    assert (looked["job"], looked["ad"]["title"], looked["url"]) == (None, TITLE, ASHBY)


# Their own jobs


async def test_what_they_say_goes_before_what_the_ad_says(app: FastAPI, mira: Person) -> None:
    looked = await mira.look(URL)
    ella = {"name": "Ella Kivi", "role": "Recruiter", "email": "ella@example.fi", "phone": None}
    job = await mira.add(
        looked, title=" Senior  Backend Developer ", location="Oulu", work_mode="remote",
        closes_on="2027-02-01", salary="5000-6000 €/kk", contacts=[ella, {"name": " "}],
    )  # fmt: skip
    assert (job["title"], job["cities"]) == ("Senior Backend Developer", ["Oulu"])
    assert (job["work_mode"], job["closes_on"]) == ("remote", "2027-02-01")
    # The ad doesn't say so, they do.
    assert (job["salary"], job["salary_text"]) == ("€5,000 to €6,000 a month", None)
    assert job["contacts"] == [ella] and job["closing_text"] is None

    # Newer rules read the ad again, and leave alone what somebody has said.
    async with app.state.sessionmaker() as session:
        await session.execute(update(Job).values(reader_version=1))
        assert await read_ads(session) == 1
        await session.commit()
    path = f"/jobs/{job['id']}"
    assert await mira.ask("GET", path) == job | {"match": (await mira.ask("GET", path))["match"]}

    # They can still change their mind, and what's empty stays empty.
    facts = {"title": TITLE, "company": COMPANY, "location": "Tampere", "url": URL}
    facts["salary"] = "By the collective agreement"
    corrected = await mira.ask("PUT", path, 200, **facts)
    assert (corrected["title"], corrected["cities"]) == (TITLE, ["Tampere"])
    assert corrected["salary"] == "By the collective agreement"
    assert not any(corrected[name] for name in ("closes_on", "contacts", "work_mode"))
    assert corrected["description_html"] == job["description_html"]


async def test_only_what_differs_from_the_ad_is_written_down(app: FastAPI, mira: Person) -> None:
    async def stated() -> Any:
        async with app.state.sessionmaker() as session:
            return await session.scalar(select(Job.stated))

    looked = await mira.look(URL)
    await mira.add(looked)
    assert await stated() is None
    # The same ad once more is the same job, with what they say about it now.
    await mira.add(looked, closes_on=None)
    assert await stated() == {"closes_on": None}
    assert (await mira.ask("GET", "/jobs"))["items"][0]["closes_on"] is None


async def test_an_added_job_is_only_theirs(mira: Person, other: Person) -> None:
    looked = await mira.look(URL)
    job = await mira.add(looked)
    path = f"/jobs/{job['id']}"
    assert (
        await mira.ask(
            "GET",
            "/jobs",
        )
    )["total"] == 1
    assert (await mira.ask("GET", "/jobs/filters"))["open_jobs"] == 1

    assert (await other.ask("GET", "/jobs"))["total"] == 0
    assert (await other.ask("GET", "/jobs/filters"))["open_jobs"] == 0
    facts = {"title": "Mine now", "company": "Someone Oy"}
    for method, body in (("GET", {}), ("PUT", facts), ("DELETE", {})):
        await other.ask(method, path, 404, **body)
    assert (await other.look(URL))["job"] is None
    assert (await other.add(looked))["id"] != job["id"]

    assert (await mira.add(looked))["id"] == job["id"]
    await mira.ask("DELETE", path, 204)
    assert (await mira.ask("GET", "/jobs"))["total"] == 0


async def test_jobs_from_boards_are_nobodys(mira: Person, boards: respx.MockRouter) -> None:
    boards.get("https://boards-api.greenhouse.io/v1/boards/acme/jobs?content=true").respond(
        json={"jobs": [greenhouse_job(55)]}
    )
    job = (await mira.look("https://job-boards.greenhouse.io/acme/jobs/55"))["job"]
    path = f"/jobs/{job['id']}"
    await mira.ask("DELETE", path, 404)
    await mira.ask("PUT", path, 404, title="Mine now", company="Someone Oy")


async def test_what_cannot_be_a_job(mira: Person) -> None:
    text = "We build software for harbours in Tampere and look for someone who likes boats. " * 4
    good = an_ad(TITLE, COMPANY, text)
    short = (await mira.ask("POST", "/jobs", 422, **good | {"html": "<p>Come!</p>"}))["error"]
    assert "too short" in short["message"]
    assert [field["path"] for field in short["fields"]] == ["html"]
    wrong: dict[str, Any] = {
        "title": "  ", "company": "", "closes_on": "soon", "work_mode": "at sea",
        "contacts": [{"email": "neea"}], "url": "javascript:alert(1)",
    }  # fmt: skip
    problem = (await mira.ask("POST", "/jobs", 422, **good | wrong))["error"]
    assert {field["path"] for field in problem["fields"]} == {
        "title", "company", "closes_on", "work_mode", "contacts.0.email", "url",
    }  # fmt: skip


async def test_the_code_in_an_ad_never_reaches_a_page(mira: Person) -> None:
    text = "We build software for harbours in Tampere and look for someone who likes boats. " * 4
    bad = '<img src=x onerror=alert(1)><a href="javascript:alert(1)">Apply</a><script>x()</script>'
    job = await mira.ask("POST", "/jobs", title=TITLE, company=COMPANY, html=f"<p>{text}</p>{bad}")
    html = job["description_html"]
    assert "Apply" in html and not any(
        word in html for word in ("script", "onerror", "<img", "x()")
    )


async def test_so_many_jobs_a_day(mira: Person, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(DAILY_LIMITS, "add_job", 1)
    text = "We build software for harbours in Tampere and look for someone who likes boats. " * 4
    # What isn't an ad doesn't count.
    await mira.ask("POST", "/jobs", 422, title=TITLE, company=COMPANY, html="<p>Come!</p>")
    await mira.ask("POST", "/jobs", **an_ad(TITLE, COMPANY, text))
    refused = (await mira.ask("POST", "/jobs", 429, **an_ad(TITLE, COMPANY, f"{text}!")))["error"]
    assert refused["code"] == "daily_limit"


async def test_a_day_that_nobody_meant(mira: Person) -> None:
    """A last day in the past is what the ad said. The job stays open to be read."""
    looked = await mira.look(URL)
    yesterday = date.today() - timedelta(days=1)
    job = await mira.add(looked, closes_on=yesterday.isoformat())
    assert job["closes_on"] == yesterday.isoformat() and job["closed_at"] is None
