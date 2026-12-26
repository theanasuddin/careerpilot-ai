"""The demo: a story that always ends today, and a copy of it for whoever opens it."""

import asyncio
import uuid
from collections import Counter
from collections.abc import Awaitable, Callable
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from typing import Any

import httpx
import pytest
import respx
from fastapi import FastAPI
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from landswell.api import applications
from landswell.api import demo as route
from landswell.core.config import Settings
from landswell.core.limits import Limiter
from landswell.db.models import (
    Application,
    ApplicationCv,
    ApplicationEvent,
    ApplicationText,
    DemoVisitor,
    Job,
    Profile,
    Task,
)
from landswell.db.usage import DAILY_LIMITS
from landswell.demo import DEMO_PERSON, ahead, visitors
from landswell.demo.stage import ZONE, queue_demo_day, set_the_stage
from landswell.demo.story import BOARD, HARBOURS, READING, SIGNATURE, TILLS, WIND
from landswell.demo.visitors import AT_LEAST, LASTS, clear_out
from landswell.jobs import refresh
from landswell.jobs.reading import write_english
from landswell.letters.review import advice_on
from landswell.letters.sources import read_both_sides
from landswell.letters.store import look_over
from landswell.letters.write import problems_of
from landswell.matching.meaning import embed_ads
from landswell.tasks.tick import run_tick
from tests.agent_helpers import FERRIES, PIPELINES, Opening, add_openings
from tests.agent_helpers import SAUNAS as THREE_DAYS_OLD
from tests.conftest import TokenFactory, auth
from tests.jobs_helpers import an_ad
from tests.letter_helpers import BUSY, code, sentence
from tests.letter_helpers import Letters as Browser
from tests.matching_helpers import EMBEDDINGS, vectors_reply

pytestmark = [pytest.mark.db, pytest.mark.usefixtures("db")]

# She saved this one in the evening three days ago, and late at night an ad of three days is newer.
SAUNAS = replace(THREE_DAYS_OLD, days_old=4)
# The one that visitors get to settle.
IN_DOUBT = "I've led a team of five developers."

type Visit = Callable[[], Awaitable[Browser]]


@pytest.fixture(autouse=True)
def patient(monkeypatch: pytest.MonkeyPatch) -> None:
    """All tests come from one address."""
    monkeypatch.setattr(route, "_copies", Limiter(100, 60))


@pytest.fixture
async def ids(app: FastAPI) -> dict[Opening, int]:
    """Three real jobs, and the demo's own ads next to them."""
    async with app.state.sessionmaker() as session:
        ids = await add_openings(session, FERRIES, SAUNAS, PIPELINES)
        await set_the_stage(session, datetime.now(ZONE).date())
        await session.commit()
    return ids


@pytest.fixture
def visit(client: httpx.AsyncClient, ids: dict[Opening, int]) -> Visit:
    async def come_in() -> Browser:
        response = await client.post("/demo")
        assert response.status_code == 200, response.text
        return Browser(client, auth(response.json()["token"]))

    return come_in


async def board_of(browser: Browser) -> dict[str, Any]:
    """The applications by employer."""
    items = (await browser.done("GET", "/applications"))["items"]
    return {item["job"]["company"]["name"]: item for item in items}


# The story


async def told(app: FastAPI) -> list[Any]:
    """Everything on her board, without the IDs."""
    async with app.state.sessionmaker() as session:
        found = await session.execute(
            select(Application, Job).join(Job).where(Application.user_id == DEMO_PERSON)
        )
        story: list[Any] = []
        for application, job in found:
            events = await session.scalars(
                select(ApplicationEvent)
                .where(ApplicationEvent.application_id == application.id)
                .order_by(ApplicationEvent.id)
            )
            story.append(
                (
                    job.company_name, job.id, application.stage, application.outcome,
                    application.applied_on, application.next_step, application.next_on,
                    application.created_at, application.moved_at, application.updated_at,
                    [(event.kind, event.stage, event.at, event.text) for event in events],
                )
            )  # fmt: skip
        return sorted(story, key=lambda each: each[0])


A_WEEK = [datetime.now(ZONE).date() + timedelta(days=ahead) for ahead in range(7)]
HOLIDAYS = {(1, 1), (1, 6), (5, 1), (12, 6), (12, 24), (12, 25), (12, 26)}


def is_a_workday(day: date) -> bool:
    return day.weekday() < 5 and (day.month, day.day) not in HOLIDAYS


@pytest.mark.parametrize("today", [*A_WEEK, *(date(2027, 12, day) for day in (22, 23, 26, 29))])
async def test_the_story_fits_every_day(app: FastAPI, today: date) -> None:
    versions = []
    for _ in range(2):
        async with app.state.sessionmaker() as session:
            await set_the_stage(session, today)
            await session.commit()
        versions.append(await told(app))
    story, again = versions
    assert story == again and len(story) == len(BOARD)

    employers = {ad.company: ad for ad in BOARD}
    for company, _, stage, _, applied_on, step, next_on, created, moved, updated, events in story:
        times = [at for _, _, at, _ in events]
        assert times == sorted(times) and times[-1] <= updated, company
        assert times[0] == created <= moved, company
        assert updated.astimezone(ZONE).date() < today, company
        # It's as if everything had happened on days when people are at work.
        calls = [at.astimezone(ZONE) for kind, to, at, _ in events if to and to != "saved"]
        assert all(is_a_workday(at.date()) for at in calls if 9 <= at.hour < 18), company
        assert (applied_on is None) == (stage == "saved"), company
        sent = [at for _, to, at, _ in events if to == "applied"]
        papers = [at for kind, _, at, _ in events if kind in ("letter", "answer", "cv")]
        assert not sent or all(at < sent[0] for at in papers), company
        assert (step is None) == (next_on is None)
        if next_on:
            assert today < next_on <= today + timedelta(days=5) and is_a_workday(next_on), company
    async with app.state.sessionmaker() as session:
        for job in await session.scalars(select(Job)):
            ad = employers[job.company_name]
            assert (job.closed_at is not None) == (ad in (READING, TILLS))
            assert job.listed_at < next(row[7] for row in story if row[0] == job.company_name)
            assert not job.closed_at or job.closed_at.astimezone(ZONE).date() < today


async def test_her_board(app: FastAPI, visit: Visit, ids: dict[Opening, int]) -> None:
    mira = await visit()

    me = await mira.done("GET", "/me")
    assert (me["profile"]["full_name"], me["email"]) == ("Mira Lind", None)
    board = await board_of(mira)
    assert Counter(each["stage"] for each in board.values()) == {
        "saved": 3, "applied": 2, "interview": 1, "offer": 1, "closed": 2,
    }  # fmt: skip
    real = {name: each["job"] for name, each in board.items() if not each["job"]["made_up"]}
    # Data pipelines in Helsinki suit her less than the two backend jobs.
    assert {job["id"] for job in real.values()} == {ids[FERRIES], ids[SAUNAS]}
    assert not any(each["job"]["mine"] for each in board.values())

    harbours = board[HARBOURS.company]
    assert (harbours["letter"]["state"], harbours["job"]["match"]["strength"]) == (
        "draft",
        "strong",
    )
    closes = datetime.now(ZONE).date() + timedelta(days=5)
    assert date.fromisoformat(harbours["job"]["closes_on"]) == closes
    nudges = await mira.done("GET", "/applications/nudges")
    assert "No answer yet from Suopursu Systems" in [nudge["title"] for nudge in nudges]
    # It says so in the ad too, for those who don't look at the label.
    job = await mira.done("GET", f"/jobs/{harbours['job']['id']}")
    assert "Kaarnavene Labs doesn't exist" in job["description_html"]


async def test_her_signature(visit: Visit) -> None:
    browser, another = await visit(), await visit()
    page = await browser.done("GET", "/design")
    assert page["choices"]["signature"] is True
    assert page["signature"] == SIGNATURE.model_dump(mode="json")
    # Whoever draws another has it for themselves.
    square = {"width": 9, "height": 9, "shapes": [[0, 0, 9, 0, 9, 9, 0, 9]]}
    assert await browser.done("PUT", "/design/signature", **square) == square
    assert (await another.done("GET", "/design"))["signature"] == page["signature"]


async def test_her_searches(visit: Visit) -> None:
    mira, other = await visit(), await visit()

    async def names(whose: Browser) -> list[str]:
        return [each["name"] for each in (await whose.done("GET", "/searches"))["items"]]

    python, remote = (await mira.done("GET", "/searches"))["items"]
    # The ads for her tests came in just now, and she looked days ago.
    assert python["filters"]["country"] == ["FI"] and python["new_jobs"] > 0
    asked = {"q": "python", "country": "FI", "new_since": python["looked_at"]}
    assert (await mira.done("GET", "/jobs", params=asked))["total"] == python["new_jobs"]

    assert (await mira.ask("DELETE", f"/searches/{remote['id']}")).status_code == 204
    assert await names(mira) == [python["name"]]
    assert await names(other) == [python["name"], remote["name"]]


async def test_lists_and_numbers_are_about_real_jobs(visit: Visit, ids: dict[Opening, int]) -> None:
    mira = await visit()
    made_up = {ad.company for ad in BOARD}
    board = await board_of(mira)
    assert made_up <= board.keys()

    jobs = await mira.done("GET", "/jobs?places=all")
    assert {job["id"] for job in jobs["items"]} == set(ids.values()) and jobs["total"] == len(ids)
    filters = await mira.done("GET", "/jobs/filters?places=all")
    assert sum(each["count"] for each in filters["finnish"]) == len(ids)
    market = (await mira.done("GET", "/insights"))["market"]
    assert market["open_jobs"] == len(ids)
    assert not made_up & {each["name"] for each in market["employers"]}
    # Not even one that they take off the board comes up as a match for them.
    gone = board[HARBOURS.company]["id"]
    assert (await mira.ask("DELETE", f"/applications/{gone}")).status_code == 204
    best = await mira.done("GET", "/matches/best")
    assert not made_up & {job["company"]["name"] for job in best["items"]}


async def test_the_numbers_on_the_first_page(
    client: httpx.AsyncClient, visit: Visit, ids: dict[Opening, int]
) -> None:
    await visit()
    employers = {opening.company for opening in ids}
    response = await client.get("/numbers")
    assert response.json() == {"open_jobs": len(ids), "employers": len(employers)}


async def test_mira_stays(visit: Visit) -> None:
    mira = await visit()
    refused = await mira.ask("DELETE", "/me")
    assert code(refused) == (403, "demo")
    assert "Leave the demo" in refused.json()["error"]["message"]
    # They can see what a file with everything in it looks like.
    everything = await mira.done("GET", "/me/export")
    assert everything["profiles"][0]["full_name"] == "Mira Lind"
    assert len(everything["applications"]) == len(await board_of(mira))


async def test_her_cvs_say_how_they_were_made(visit: Visit) -> None:
    mira = await visit()
    board = await board_of(mira)
    said = {}
    for company in (HARBOURS.company, WIND.company):
        cv = await mira.done("GET", f"/applications/{board[company]['id']}/cv")
        assert cv["steps"][0]["title"] == "Read the ad and your CV"
        said[company] = (cv["steps"][1]["title"], cv["steps"][1]["found"])
    assert said == {
        HARBOURS.company: (
            "Checked 4 new wordings against your profile",
            "1 says more than it does, so that one asks you.",
        ),
        WIND.company: (
            "Checked 2 new wordings against your profile",
            "1 says more than it does, so that one asks you.",
        ),
    }


async def test_what_the_story_claims(app: FastAPI, ids: dict[Opening, int]) -> None:
    """Every sentence in her letters and answers stands on something, but for one on purpose."""
    async with app.state.sessionmaker() as session:
        found = await session.execute(
            select(ApplicationText, Application)
            .join(Application)
            .where(Application.user_id == DEMO_PERSON)
        )
        problems = {}
        for text, application in found.all():
            review = look_over(text, await read_both_sides(session, application))
            problems |= {each.text: problems_of(each) for each in review.sentences}
            assert not advice_on(review, letter=text.kind == "letter"), text.body
            if text.max_chars:
                assert len(text.body) <= text.max_chars
        assert [text for text, wrong in problems.items() if wrong] == [IN_DOUBT]

        cvs = (await session.scalars(select(ApplicationCv))).all()
        changes = [change for cv in cvs for change in cv.changes]
        assert len(cvs) == 2 and all(change["ad"] for change in changes if change["why"])
        # Each says something she hasn't said herself, and the page asks about that.
        doubts = [doubt for change in changes for doubt in change["doubts"]]
        assert len(doubts) == 2, doubts


# A visitor's copy


async def test_what_they_change_is_theirs_alone(
    app: FastAPI, visit: Visit, make_token: TokenFactory
) -> None:
    before = await told(app)
    one, other = await visit(), await visit()
    mine = (await board_of(one))[HARBOURS.company]
    theirs = (await board_of(other))[HARBOURS.company]
    assert mine["id"] != theirs["id"]
    assert code(await other.ask("GET", f"/applications/{mine['id']}")) == (404, "not_found")

    one.application, other.application = mine["id"], theirs["id"]
    letter = await one.now()
    assert letter["in_doubt"] == 1 and sentence(letter, IN_DOUBT)["doubts"]
    path = f"/texts/{letter['id']}"
    assert code(await one.ask("POST", f"{path}/approve")) == (409, "in_doubt")
    assert (await one.decide(letter, IN_DOUBT, "remove"))["in_doubt"] == 0
    assert (await one.done("POST", f"{path}/approve"))["status"] == "approved"
    assert (await one.ask("GET", f"{path}/word")).status_code == 200
    moved = await one.done("PATCH", f"/applications/{mine['id']}", stage="applied")
    assert (moved["stage"], moved["applied_on"]) == ("applied", str(datetime.now(ZONE).date()))
    cv = await one.done("POST", f"/applications/{mine['id']}/cv/accept")
    assert cv
    profile = (await one.done("GET", "/me"))["profile"]
    changed = {"full_name": "Somebody else", "headline": profile["headline"]}
    assert (await one.done("PUT", "/me/profile", **changed))["full_name"] == "Somebody else"

    assert (await board_of(other))[HARBOURS.company]["stage"] == "saved"
    assert (await other.now())["in_doubt"] == 1
    assert (await other.done("GET", "/me"))["profile"]["full_name"] == "Mira Lind"
    assert await told(app) == before


async def test_its_gone_after_a_day(app: FastAPI, visit: Visit) -> None:
    first, second = await visit(), await visit()
    async with app.state.sessionmaker() as session:
        # The oldest one.
        oldest = select(DemoVisitor.user_id).order_by(DemoVisitor.created_at).limit(1)
        await session.execute(
            update(DemoVisitor)
            .where(DemoVisitor.user_id == oldest.scalar_subquery())
            .values(created_at=func.now() - LASTS)
        )
        await session.commit()
    assert code(await first.ask("GET", "/me")) == (401, "demo_over")
    async with app.state.sessionmaker() as session:
        assert await clear_out(session) == 1
        await session.commit()
        assert await session.scalar(select(func.count()).select_from(Profile)) == 2

    # Leaving early makes room for somebody else.
    assert (await second.ask("DELETE", "/demo")).status_code == 204
    assert code(await second.ask("GET", "/me")) == (401, "demo_over")
    async with app.state.sessionmaker() as session:
        assert await session.scalar(select(func.count()).select_from(Profile)) == 1
        assert await session.scalar(select(func.count()).select_from(Application)) == 9


async def test_leaving_while_a_page_still_loads(
    visit: Visit, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    async def broken(session: AsyncSession, visitor: uuid.UUID) -> None:
        raise LookupError("No row was found when one was required")

    async def leave_first(session: AsyncSession, visitor: uuid.UUID) -> None:
        await visitors.leave(session, visitor)
        await broken(session, visitor)

    mira = await visit()
    monkeypatch.setattr(applications, "read_viewer", leave_first)
    assert code(await mira.ask("GET", "/applications")) == (401, "demo_over")
    assert "Unhandled" not in caplog.text

    # For someone who's still here, it's our mistake.
    mira = await visit()
    monkeypatch.setattr(applications, "read_viewer", broken)
    assert code(await mira.ask("GET", "/applications")) == (500, "server_error")
    assert "Unhandled error on GET /applications" in caplog.text


async def test_when_the_house_is_full(
    app: FastAPI, client: httpx.AsyncClient, visit: Visit, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(visitors, "ROOM", 2)
    first, second = await visit(), await visit()
    assert code(await client.post("/demo")) == (503, "demo_full")
    # Those who have had their copy for a while make way.
    async with app.state.sessionmaker() as session:
        await session.execute(
            update(DemoVisitor).values(created_at=DemoVisitor.created_at - AT_LEAST)
        )
        await session.commit()
    third = await visit()
    assert code(await first.ask("GET", "/me")) == (401, "demo_over")
    assert await second.done("GET", "/me") and await third.done("GET", "/me")


async def test_arriving_at_the_same_time(
    app: FastAPI, client: httpx.AsyncClient, visit: Visit, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(visitors, "ROOM", 3)
    for _ in range(3):
        await visit()
    async with app.state.sessionmaker() as session:
        await session.execute(
            update(DemoVisitor).values(created_at=DemoVisitor.created_at - AT_LEAST)
        )
        await session.commit()
    # Each of them takes the room of another old copy.
    answers = await asyncio.gather(*(client.post("/demo") for _ in range(3)))
    assert [answer.status_code for answer in answers] == [200, 200, 200]
    async with app.state.sessionmaker() as session:
        assert await session.scalar(select(func.count()).select_from(DemoVisitor)) == 3


async def test_opening_it(client: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch) -> None:
    # The scheduler sets the stage within a minute of the first deployment.
    assert code(await client.post("/demo")) == (503, "demo_not_ready")
    monkeypatch.setattr(route, "_copies", Limiter(1, 60))
    here = {"x-real-ip": "192.0.2.1"}
    assert code(await client.post("/demo", headers=here)) == (503, "demo_not_ready")
    assert code(await client.post("/demo", headers=here)) == (429, "too_many")
    there = {"x-real-ip": "192.0.2.2"}
    assert code(await client.post("/demo", headers=there)) == (503, "demo_not_ready")


async def test_a_copy_takes_so_many_changes(visit: Visit, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(DAILY_LIMITS, "change_in_demo", 2)
    mira, someone = await visit(), await visit()
    application = (await board_of(mira))[WIND.company]["id"]
    step = {"next": {"text": "Ask about the on-call shifts"}}
    for _ in range(2):
        await mira.done("PATCH", f"/applications/{application}", json=step)
    refused = await mira.ask("PATCH", f"/applications/{application}", json=step)
    assert code(refused) == (403, "demo") and "open a new one" in refused.json()["error"]["message"]
    # Looking around costs nothing, and the way out is always open.
    assert await mira.done("GET", f"/applications/{application}")
    assert (await mira.ask("DELETE", "/demo")).status_code == 204
    theirs = (await board_of(someone))[WIND.company]["id"]
    await someone.done("PATCH", f"/applications/{theirs}", json=step)


async def test_what_the_demo_does_not_do(visit: Visit) -> None:
    mira = await visit()
    harbours = (await board_of(mira))[HARBOURS.company]
    mira.application = harbours["id"]
    application, document = f"/applications/{harbours['id']}", f"/documents/{uuid.uuid4()}"
    text = f"/texts/{(await mira.now())['id']}"
    asked: list[tuple[str, str, dict[str, Any]]] = [
        ("POST", "/documents", {}),
        ("POST", f"{document}/read", {}),
        ("GET", f"{document}/file", {}),
        ("DELETE", document, {}),
        ("POST", "/jobs/look", {"text": "https://jobs.lever.co/acme/1"}),
        ("GET", "/models", {}),
        ("GET", "/models/choices", {}),
        ("PUT", "/models/choices/writing", {"name": "gpt-oss-120b"}),
        ("GET", "/models/offered", {}),
        ("GET", "/models/account", {}),
        ("POST", "/models/account", {"code": "c", "verifier": "v" * 43}),
        ("DELETE", "/models/account", {}),
        ("POST", "/companies/look", {"what": "Acme"}),
        ("POST", "/companies", {"url": "https://jobs.lever.co/acme"}),
        ("POST", f"/jobs/{harbours['job']['id']}/explanation", {}),
        ("POST", "/ratings", {}),
        ("POST", "/emails/try", {}),
        ("POST", "/messages", {"message": "Hello", "page": "/today"}),
        ("POST", f"{application}/letter", {"short": False}),
        ("POST", f"{application}/cv", {}),
        ("POST", f"{text}/draft", {}),
        ("POST", f"{text}/sentences/again", {"sentence": IN_DOUBT}),
        ("POST", "/agent/runs", {"goal": "Write me a poem"}),
    ]
    for method, path, body in asked:
        response = await mira.ask(method, path, **body)
        assert code(response) == (403, "demo"), (path, response.text)
        # The words are for someone who has just clicked on something.
        assert "demo" in response.json()["error"]["message"]


async def test_nobody_else_sees_the_made_up_ads(
    app: FastAPI, client: httpx.AsyncClient, visit: Visit, make_token: TokenFactory,
    ids: dict[Opening, int],
) -> None:  # fmt: skip
    mira = await visit()
    made_up = (await board_of(mira))[HARBOURS.company]["job"]["id"]
    someone = Browser(client, auth(make_token(user_id=uuid.uuid4())))

    assert (await mira.done("GET", f"/jobs/{made_up}"))["made_up"]
    assert (await someone.done("GET", "/jobs?q=Kaarnavene"))["total"] == 0
    assert (await someone.done("GET", "/jobs"))["total"] == len(ids)
    assert code(await someone.ask("GET", f"/jobs/{made_up}")) == (404, "not_found")
    assert code(await someone.ask("PUT", f"/jobs/{made_up}/saved")) == (404, "not_found")
    # Nobody can throw them away either.
    assert (await mira.ask("DELETE", f"/jobs/{made_up}")).status_code in (404, 409)

    text = "We need someone who builds services in Python and PostgreSQL. " * 5
    added = await mira.done("POST", "/jobs", **an_ad("Backend Developer", "Example Oy", text))
    assert added["mine"] and not added["made_up"]
    path = f"/jobs/{added['id']}"
    assert code(await (await visit()).ask("GET", path)) == (404, "not_found")
    assert (await mira.ask("DELETE", "/demo")).status_code == 204
    async with app.state.sessionmaker() as session:
        assert await session.get(Job, added["id"]) is None
        assert await session.get(Job, made_up)


async def test_what_they_add_goes_to_no_model(
    app: FastAPI, settings: Settings, visit: Visit
) -> None:
    mira = await visit()
    text = (
        "Etsimme kehittäjää, joka osaa Pythonia ja SQL:ää. Työskentelet tiimissämme "
        "Tampereella ja rakennat palveluita asiakkaillemme. " * 3
    )
    looked = await mira.done("POST", "/jobs/look", text=text)
    assert looked["ad"]["html"].startswith("<p>Etsimme kehittäjää")
    added = await mira.done("POST", "/jobs", **an_ad("Ohjelmistokehittäjä", "Example Oy", text))
    assert added["language"] == "fi" and added["match"]
    with respx.mock(assert_all_called=False) as net:
        vectors = net.post(url__startswith=EMBEDDINGS).mock(side_effect=vectors_reply)
        async with app.state.sessionmaker() as session:
            assert not await write_english(session, settings, added["id"])
            while await embed_ads(session, settings):
                pass
        sent = b"".join(call.request.content for call in vectors.calls)
    assert b"harbours" in sent and "Ohjelmistokehitt" not in sent.decode()


# The scheduler


async def test_the_scheduler_sets_the_stage(
    app: FastAPI, settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    turns: list[Any] = []

    async def take_turn(*given: Any) -> None:
        turns.append(given[-1])

    monkeypatch.setattr(ahead, "take_turn", take_turn)
    monkeypatch.setattr(refresh, "WATCHLIST", ())
    ours = settings.model_copy(update={"has_demo": True})
    async with app.state.sessionmaker() as session:
        night = datetime(2026, 12, 23, 21, 30, tzinfo=UTC)
        assert await queue_demo_day(session, night)
        assert not await queue_demo_day(session, night)
        # Half an hour later it's tomorrow in Helsinki.
        assert await queue_demo_day(session, night + timedelta(minutes=30))
        await session.rollback()
    with respx.mock:
        # The model behind the scores.
        respx.route().mock(return_value=BUSY)
        for _ in range(2):
            await run_tick(app.state.sessionmaker, settings=ours, budget_seconds=5)
    async with app.state.sessionmaker() as session:
        tasks = {task.kind: task for task in await session.scalars(select(Task))}
        assert (tasks["demo_day"].status, tasks["demo_day"].attempts) == ("done", 1)
        # In the night it waits for the morning.
        assert (tasks["demo_ahead"].status == "done") == bool(turns)
        assert len((await session.scalars(select(Application))).all()) == len(BOARD)


async def test_someone_with_an_account_can_leave_too(
    client: httpx.AsyncClient, make_token: TokenFactory
) -> None:
    """For a page that didn't notice the change. Nothing happens to them."""
    mine = auth(make_token(user_id=uuid.uuid4()))
    assert (await client.get("/me", headers=mine)).status_code == 200
    assert (await client.delete("/demo", headers=mine)).status_code == 204
    assert (await client.get("/me", headers=mine)).status_code == 200
    assert (await client.delete("/demo")).status_code == 401
