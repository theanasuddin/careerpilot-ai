"""Finding the job board behind a name or an address, and reading it from then on."""

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
import pytest
import respx
from fastapi import FastAPI
from sqlalchemy import select

from careerpilot.api import companies as route
from careerpilot.core.limits import Limiter
from careerpilot.db.models import Company
from careerpilot.db.usage import DAILY_LIMITS
from careerpilot.jobs import employers
from careerpilot.jobs.employers import name_of
from careerpilot.jobs.ingest import ingest_board
from careerpilot.sources.base import Board
from tests.conftest import TokenFactory, auth
from tests.jobs_helpers import add_company, posting
from tests.sources_fixtures import TEAMTAILOR_RSS, ashby_job, greenhouse_job

pytestmark = [pytest.mark.db, pytest.mark.usefixtures("db")]

TEXAS = {"name": "Austin, TX"}


class Boards:
    """The job boards out there. Nobody is at home unless a test puts a board up."""

    def __init__(self) -> None:
        self.up: dict[str, dict[str, Any]] = {}
        self.asked: list[str] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.asked.append(str(request.url))
        return httpx.Response(**self.up.get(str(request.url), {"status_code": 404}))

    def greenhouse(self, token: str, *jobs: dict[str, Any], status: int = 200) -> None:
        # Most of them don't say what the employer is called.
        listed = [greenhouse_job(at, company_name=None, **job) for at, job in enumerate(jobs, 1)]
        self.up[f"https://boards-api.greenhouse.io/v1/boards/{token}/jobs?content=true"] = {
            "status_code": status,
            "json": {"jobs": listed},
        }

    def ashby(self, token: str, *jobs: dict[str, Any]) -> None:
        ids = (f"0a1b2c3d-1111-2222-3333-{at:012}" for at in range(len(jobs)))
        listed = [ashby_job(at, **job) for at, job in zip(ids, jobs, strict=True)]
        url = f"https://api.ashbyhq.com/posting-api/job-board/{token}?includeCompensation=true"
        self.up[url] = {"status_code": 200, "json": {"jobs": listed}}

    def teamtailor(self, host: str, feed: str) -> None:
        self.up[f"https://{host}/jobs.rss"] = {"status_code": 200, "text": feed}

    def names_tried(self) -> list[str]:
        """On one of the systems, in place of all of them."""
        return [url.split("/")[-1].split("?")[0] for url in self.asked if "ashbyhq" in url]


@pytest.fixture
def boards() -> Iterator[Boards]:
    there = Boards()
    with respx.mock(assert_all_called=False) as router:
        router.route().mock(side_effect=there)
        yield there


class Person:
    def __init__(self, client: httpx.AsyncClient, token: str) -> None:
        self.client = client
        self.headers = auth(token)

    async def ask(self, method: str, path: str, status: int = 200, **more: Any) -> Any:
        answer = await self.client.request(method, path, headers=self.headers, **more)
        assert answer.status_code == status, answer.text
        return answer.json()

    async def look(self, what: str, status: int = 200) -> Any:
        return await self.ask("POST", "/companies/look", status, json={"what": what})

    async def add(self, url: str, status: int = 200) -> Any:
        return await self.ask("POST", "/companies", status, json={"url": url})

    async def left_today(self) -> int:
        shares = (await self.ask("GET", "/me/shares"))["shares"]
        return next(each["left"] for each in shares if each["what"] == "add_employer")


@pytest.fixture
def person(client: httpx.AsyncClient, make_token: TokenFactory) -> Person:
    return Person(client, make_token())


# Looking


async def test_a_name_leads_to_the_board(person: Person, boards: Boards) -> None:
    said = "&lt;p&gt;At Example Labs we build maps. See examplelabs.com.&lt;/p&gt;"
    boards.greenhouse(
        "examplelabs",
        {"content": said},
        # One opening, listed once for each city.
        {"content": said, "location": {"name": "Berlin, Germany"}},
        {"title": "Designer", "content": said, "location": {"name": "Remote, EMEA"}},
        {"title": "Office Manager", "content": said, "location": TEXAS},
        {"title": "Open application", "content": said},
    )

    there = await person.look(" Example  Labs Oy ")

    assert there["known"] == []
    assert there["found"] == [
        {
            "name": "Example Labs",
            "ats": "greenhouse",
            "page": "https://job-boards.greenhouse.io/examplelabs",
            "open_jobs": 2,
            "examples": [
                {"title": "Senior Data Engineer", "place": "Helsinki, Finland"},
                {"title": "Designer", "place": "Remote, EMEA"},
            ],
        }
    ]
    # With many jobs, they come from all over the board.
    boards.ashby("many", *({"title": f"Job {at}"} for at in range(8)))
    examples = (await person.look("Many"))["found"][0]["examples"]
    assert [each["title"] for each in examples] == ["Job 0", "Job 2", "Job 4"]
    # Nothing is kept from looking.
    assert await person.ask("GET", "/companies") == []


@pytest.mark.parametrize(
    ("what", "first", "then"),
    [
        ("The Example Group Oyj", ["theexamplegroup", "example"], ["theexamplegroupoyj"]),
        ("Example", ["example", "exampleoy"], []),
        ("Ääkköset & Co", ["aakkosetco", "aakkoset"], ["aakkoset-co", "aakkosetcooy"]),
        ("https://careers.example.io/jobs/1?x=2", ["example", "exampleio"], ["exampleoy"]),
        ("www.example-labs.co.uk", ["example-labs", "example-labsuk"], ["examplelabs"]),
    ],
)
async def test_what_a_board_may_be_called(
    person: Person, boards: Boards, what: str, first: list[str], then: list[str]
) -> None:
    assert await person.look(what) == {"known": [], "found": []}
    tried = boards.names_tried()
    assert tried[: len(first)] == first
    assert set(then) <= set(tried[len(first) :])
    assert len(boards.asked) == 7 * len(tried)

    # The rest is only tried when the likelier ones aren't there.
    boards.ashby(first[-1], {})
    boards.asked.clear()
    assert len((await person.look(what))["found"]) == 1
    assert not set(then) & set(boards.names_tried())


async def test_an_employer_we_read_already(app: FastAPI, person: Person, boards: Boards) -> None:
    async with app.state.sessionmaker() as session:
        siili = await add_company(
            session, "siili", name="Siili Solutions", ats="teamtailor", board_token="siili"
        )
        wolt = await add_company(session, "wolt")
        await ingest_board(session, wolt, [posting("1", title="Senior Data Engineer")])
        await session.commit()

    for what in ("Siili", "siili solutions Oyj", "https://www.siili.com/en", "siili.teamtailor.com",
                 "https://siili.teamtailor.com/jobs/8850757-lead-data-architect"):  # fmt: skip
        there = await person.look(what)
        assert [each["id"] for each in there["known"]] == [siili.id], what
        assert there["found"] == []
    assert there["known"][0]["page"] == "https://siili.teamtailor.com"
    # Nobody had to be asked for that.
    assert boards.asked == []

    # A board under two names shows itself by its jobs.
    boards.greenhouse("woltdelivery", {})
    there = await person.look("Wolt Delivery")
    assert ([each["slug"] for each in there["known"]], there["found"]) == (["wolt"], [])


async def test_a_board_left_behind(person: Person, boards: Boards) -> None:
    boards.greenhouse("example")
    alone = await person.look("Example")
    assert [(each["ats"], each["open_jobs"]) for each in alone["found"]] == [("greenhouse", 0)]
    boards.ashby("example", {}, {"title": "Designer"})
    both = await person.look("Example")
    assert [(each["ats"], each["open_jobs"]) for each in both["found"]] == [("ashby", 2)]


@pytest.mark.parametrize(
    ("what", "status", "code"),
    [
        ("https://www.linkedin.com/company/example/jobs", 422, "not_an_employer"),
        ("https://job-boards.greenhouse.io", 422, "not_an_employer"),
        ("!?", 422, "not_an_employer"),
        ("https://jobs.lever.co/nobody", 422, "unsupported_link"),
        ("https://job-boards.greenhouse.io/broken", 502, "board_unavailable"),
        ("x", 422, "invalid_input"),
    ],
)
async def test_what_leads_nowhere(
    person: Person, boards: Boards, what: str, status: int, code: str
) -> None:
    boards.greenhouse("broken", status=503)
    assert (await person.look(what, status))["error"]["code"] == code


async def test_so_many_questions_an_hour(
    person: Person, boards: Boards, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(route, "_questions", Limiter(2, 3600))
    boards.ashby("example", {})
    await person.look("Example")
    await person.add("https://jobs.ashbyhq.com/example")
    assert (await person.look("Example", 429))["error"]["code"] == "too_many"
    assert (await person.add("https://jobs.ashbyhq.com/other", 429))["error"]["code"] == "too_many"


# Adding


async def test_adding_an_employer(app: FastAPI, person: Person, boards: Boards) -> None:
    boards.teamtailor("siili.teamtailor.com", TEAMTAILOR_RSS)
    found = (await person.look("siili"))["found"][0]
    assert (found["name"], found["open_jobs"]) == ("Siili Solutions", 2)

    added = await person.add(found["page"])

    assert (added["name"], added["slug"], added["open_jobs"]) == (
        "Siili Solutions", "teamtailor-siili", 2,
    )  # fmt: skip
    assert added["last_success_at"] and added["last_error"] is None
    assert await person.ask("GET", "/companies") == [added]
    jobs = await person.ask("GET", "/jobs", params={"company": added["slug"]})
    assert {each["title"] for each in jobs["items"]} == {
        "Lead Data Architect",
        "Thesis worker, data platforms",
    }
    assert await person.left_today() == DAILY_LIMITS["add_employer"] - 1

    # From here on it's read like the others, and a board that's there can't be added twice.
    async with app.state.sessionmaker() as session:
        company = await session.scalar(select(Company))
        assert company and not company.on_watchlist
        soon = company.next_fetch_at - datetime.now(UTC)
        assert timedelta(hours=3) < soon <= timedelta(hours=4)
    boards.asked.clear()
    assert await person.add(f"{found['page']}/jobs") == added
    assert (boards.asked, await person.left_today()) == ([], DAILY_LIMITS["add_employer"] - 1)


async def test_no_room_for_it(
    app: FastAPI, person: Person, boards: Boards, monkeypatch: pytest.MonkeyPatch
) -> None:
    async with app.state.sessionmaker() as session:
        wolt = await add_company(session, "wolt")
        await ingest_board(session, wolt, [posting("90"), posting("91", title="Designer")])
        await session.commit()
    boards.ashby("example", {}, {"title": "Designer"}, {"title": "Tester"})
    board = "https://jobs.ashbyhq.com/example"

    monkeypatch.setattr(employers, "MOST_JOBS", 2)
    problem = (await person.add(board, 409))["error"]
    assert problem["code"] == "too_many_jobs" and "3 open jobs" in problem["message"]
    link = f"{board}/0a1b2c3d-1111-2222-3333-000000000000"
    problem = (await person.ask("POST", "/jobs/import", 409, json={"url": link}))["error"]
    assert problem["code"] == "too_many_jobs"

    monkeypatch.setattr(employers, "MOST_JOBS", 3)
    monkeypatch.setattr(employers, "ROOM", 4)
    assert (await person.add(board, 409))["error"]["code"] == "no_room"
    # What didn't come of it doesn't count.
    assert await person.left_today() == DAILY_LIMITS["add_employer"]
    assert [each["name"] for each in await person.ask("GET", "/companies")] == ["Wolt"]
    monkeypatch.setattr(employers, "ROOM", 5)
    assert (await person.add(board))["open_jobs"] == 3


async def test_so_many_employers_a_day(
    person: Person, boards: Boards, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setitem(DAILY_LIMITS, "add_employer", 1)
    boards.ashby("one", {})
    boards.ashby("two", {})
    assert (await person.add("https://www.example.com/jobs", 422))["error"]["code"] == (
        "unsupported_link"
    )
    await person.add("https://jobs.ashbyhq.com/one")
    refused = (await person.add("https://jobs.ashbyhq.com/two", 429))["error"]
    assert refused["code"] == "daily_limit"


async def test_a_job_on_the_employers_own_site(
    app: FastAPI, person: Person, boards: Boards
) -> None:
    async with app.state.sessionmaker() as session:
        wolt = await add_company(session, "wolt")
        address = "https://careers.wolt.com/en/jobs/7?gh_jid=7"
        await ingest_board(session, wolt, [posting("7", url=address)])
        await session.commit()
    link = f"{address}&utm_source=news#apply"
    opened = await person.ask("POST", "/jobs/import", json={"url": link})
    assert opened["title"] == "Data Engineer" and boards.asked == []


# Names


@pytest.mark.parametrize(
    ("token", "ad", "name"),
    [
        ("n8n", "<p>n8n is a tool. Write to n8n@example.com.</p>", "n8n"),
        ("grafanalabs", "<p>Grafana Labs is remote. www.grafanalabs.com</p>", "Grafana Labs"),
        ("jetbrains", "<p>JetBrains makes tools. At JetBrains, code matters.</p>", "JetBrains"),
        ("supermetricsoy", "<p>Supermetrics moves data.</p>", "Supermetrics"),
        ("aakkoset", "<p>Ääkköset tekee kirjaimia.</p>", "Ääkköset"),
        # Nothing in the ad helps.
        ("example-labs", "<p>We make maps. Read more on example-labs.com.</p>", "Example Labs"),
        ("careers.example.com", "<p>We make maps.</p>", "Careers"),
    ],
)
def test_the_name_as_the_ads_spell_it(token: str, ad: str, name: str) -> None:
    assert name_of(Board("greenhouse", token), [posting(description_html=ad)]) == name


def test_the_name_the_board_gives_goes_first() -> None:
    jobs = [posting(company_name="Example Oy"), posting(company_name="Example Oy"), posting()]
    assert name_of(Board("recruitee", "example"), jobs) == "Example Oy"
