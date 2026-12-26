"""The letter that visitors of the demo can watch being written: how it's recorded, when that's
done again, and what they see of it."""

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
import pytest
import respx
from fastapi import FastAPI
from sqlalchemy import func, select, update

from landswell.api import demo as route
from landswell.core.config import Settings
from landswell.core.limits import Limiter
from landswell.core.steps import Step
from landswell.db.models import DemoRun, DemoVisitor, Task
from landswell.db.usage import DAILY_LIMITS
from landswell.demo import ahead, letter
from landswell.demo.ahead import Turn, take_turn
from landswell.demo.letter import FOR, GOAL, TAKES, Take, record_letter, takes_to_record
from landswell.demo.reel import GOALS, Goal, NotKept
from landswell.demo.stage import ZONE, set_the_stage
from landswell.demo.story import WIND
from landswell.demo.versions import LETTER_VERSIONS
from landswell.llm.router import NoModelAvailable
from tests.agent_helpers import SAUNAS, add_openings
from tests.conftest import auth
from tests.cv_helpers import CLOUDFLARE, GROQ, model_reply
from tests.letter_helpers import BUSY, code, fix, only_reads
from tests.letter_helpers import Letters as Browser

pytestmark = pytest.mark.db

PLAIN = Take()
DRAFT = """\
Your booking system has to hold when 140 harbours are busy on the same Friday in July. At \
Saunavuoro I built a booking service too, for shared saunas and laundry rooms, in Python and \
FastAPI with a PostgreSQL database. The search for free times took 2 s, so I gave it a better \
index, and now it takes 300 ms.

I also moved four services to Docker and set up tests that run on every pull request. Before \
that I helped 80 students with their first Java course at Tampere University.

I'd like to start with the harbours' own systems and how they talk to yours. The first thing I'd \
ask is which of them gives you the most trouble, the payment terminals or the boat lifts.

I could show you the index and how I found out what made the search slow."""
WHOLE = f"Dear Kaarnavene team,\n\n{DRAFT}\n\nKind regards,\nMira Lind"
MADE_UP = DRAFT.replace("I could show you", "I led the team there, and I could show you")
WATCHED = [
    "Read the ad and your profile",
    "Chose what goes in",
    "Wrote a first draft",
    "Checked 8 sentences",
    "Read it the way the employer would",
]


@pytest.fixture(autouse=True)
async def stage(db: None, app: FastAPI, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(route, "_copies", Limiter(100, 60))
    for pause in ("WORKS", "WORKS_AT_MOST", "READS"):
        monkeypatch.setattr(letter, pause, 0)
    async with app.state.sessionmaker() as session:
        await add_openings(session, SAUNAS)
        await set_the_stage(session, datetime.now(ZONE).date())
        await session.commit()


@pytest.fixture(autouse=True)
def groq() -> Iterator[respx.Route]:
    with respx.mock(assert_all_called=False) as net:
        net.post(CLOUDFLARE).mock(side_effect=only_reads())
        yield net.post(GROQ).mock(return_value=model_reply(DRAFT))


async def record_it(app: FastAPI, take: Take = PLAIN) -> None:
    await record_letter(app.state.sessionmaker, app.state.settings, take)


async def due(app: FastAPI, now: datetime | None = None, take: Take = PLAIN) -> bool:
    async with app.state.sessionmaker() as session:
        return take in await takes_to_record(session, now)


async def visit(client: httpx.AsyncClient) -> Browser:
    response = await client.post("/demo")
    assert response.status_code == 200, response.text
    browser = Browser(client, auth(response.json()["token"]))
    browser.application = await applied_to(browser, FOR)
    return browser


async def applied_to(browser: Browser, company: str) -> str:
    board = (await browser.done("GET", "/applications"))["items"]
    return next(each["id"] for each in board if each["job"]["company"]["name"] == company)


# Recording


async def test_a_letter_is_recorded(app: FastAPI) -> None:
    assert await due(app)
    await record_it(app)

    async with app.state.sessionmaker() as session:
        kept = (await session.scalars(select(DemoRun))).one()
        assert (kept.goal, kept.models) == (GOAL, ["qwen3.8-27b on Groq"])
        assert kept.answer["text"] == WHOLE and kept.answer["jobs"] == []
        assert [step["title"] for step in kept.frames[-1]["steps"]] == WATCHED
        # A step begins and ends, and a picture of it doesn't change with the next one.
        counts = [(len(each["steps"]), each["steps"][-1]["status"]) for each in kept.frames]
        assert counts == [(n, now) for n in range(1, 6) for now in ("working", "done")]
        # Nothing is left of the copy it was written on.
        assert not await session.scalar(select(func.count()).select_from(DemoVisitor))
    assert not await due(app)


async def test_when_a_new_one_is_due(app: FastAPI, monkeypatch: pytest.MonkeyPatch) -> None:
    await record_it(app)
    assert await due(app, datetime.now(UTC) + timedelta(days=31))
    # A model gets told something else now.
    with monkeypatch.context() as other:
        other.setattr(letter, "LETTER_VERSIONS", {**LETTER_VERSIONS, ("plain", "them"): "another"})
        assert await due(app)
    # The checks have learned something, and it wouldn't get past them today.
    async with app.state.sessionmaker() as session:
        await session.execute(
            update(DemoRun).values(answer={"text": MADE_UP, "rests_on": {}, "jobs": []})
        )
        await session.commit()
    assert await due(app)


@pytest.mark.parametrize(
    ("replies", "why"),
    [
        # Nobody finds a better way to say it, so the person would have to settle it.
        ([MADE_UP, BUSY, BUSY, BUSY, BUSY], ": \u201cI led the team.+ doesn't say you led"),
        (
            [DRAFT.split("\n\nI'd like to start")[0] + " It runs." * 8],
            ": The letter has \\d+ words",
        ),
        ([BUSY, DRAFT], "The letter is by gpt-oss-120b on Groq."),
    ],
)
async def test_only_a_good_one_is_kept(
    app: FastAPI, groq: respx.Route, replies: list[Any], why: str
) -> None:
    await record_it(app)
    said = [each if isinstance(each, httpx.Response) else model_reply(each) for each in replies]
    groq.mock(side_effect=[*said, *[BUSY] * 5])
    with pytest.raises(NotKept, match=why):
        await record_it(app)
    async with app.state.sessionmaker() as session:
        assert (await session.get_one(DemoRun, GOAL)).answer["text"] == WHOLE


async def test_what_the_checks_sent_back_is_part_of_it(app: FastAPI, groq: respx.Route) -> None:
    better = "I could show you the index and how I found out what made the search slow."
    groq.mock(side_effect=[model_reply(MADE_UP), fix(8, better)])
    await record_it(app)
    async with app.state.sessionmaker() as session:
        steps = (await session.get_one(DemoRun, GOAL)).frames[-1]["steps"]
    assert [step["title"] for step in steps[4:]] == [
        "Read it the way the employer would", "Wrote 1 sentence again", "Checked again",
    ]  # fmt: skip
    assert steps[5]["changes"][0]["now"] == better


async def test_the_letter_takes_turns_with_the_runs(
    app: FastAPI, settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    tried: list[str] = []

    async def no_run(_sessions: Any, _settings: Any, goal: Goal) -> None:
        tried.append(goal.text)
        raise NotKept("It never got to save_jobs.")

    async def no_letter(_sessions: Any, _settings: Any, take: Take) -> None:
        tried.append(take.goal)
        raise NoModelAvailable(configured=True, retry_at=None)

    async def no_interview(*_: Any) -> None:
        tried.append("the interview")
        raise NotKept("It heard nothing in the recording.")

    monkeypatch.setattr(ahead, "record", no_run)
    monkeypatch.setattr(ahead, "record_letter", no_letter)
    monkeypatch.setattr(ahead, "record_interview", no_interview)
    turn = Turn(datetime.now(ZONE).date().isoformat())
    count = len(TAKES) + 1 + len(GOALS)
    for _ in range(count + 1):
        await take_turn(app.state.sessionmaker, settings, turn)
        async with app.state.sessionmaker() as session:
            tasks = select(Task).where(Task.kind == ahead.DEMO_AHEAD).order_by(Task.id.desc())
            turn = Turn.of((await session.scalars(tasks)).first().payload)
    # Three letters first, then everything else, and the other tones after that.
    letters = [take.goal for take in TAKES]
    assert letters[:3] == [GOAL, f"{GOAL}, own, them first", f"{GOAL}, own, work first"]
    goals = [goal.text for goal in GOALS]
    assert tried == [*letters[:3], "the interview", *goals, *letters[3:], letters[0]]
    assert turn.runs == count + 1


# Watching


async def test_a_visitor_watches_it_being_written(
    app: FastAPI,
    client: httpx.AsyncClient,
    groq: respx.Route,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    for pause in ("WORKS", "WORKS_AT_MOST", "READS"):
        monkeypatch.setattr(letter, pause, 0.05)
    await record_it(app)
    asked = groq.call_count
    mira = await visit(client)
    recorded = (await mira.texts())["recorded"]
    assert recorded == {
        "application_id": mira.application,
        "company": FOR,
        "takes": [{"tone": "plain", "opens": "them"}],
    }

    # What they'd say about the job can't change a recording.
    states = await mira.states(short=True, own_words="I've sailed since I was six.")
    assert states[0]["status"] == "writing" and "I've led a team of five" in states[0]["body"]
    assert any(step["status"] == "working" for state in states for step in state["steps"])
    done = states[-1]
    assert (done["body"], done["status"]) == (WHOLE, "draft")
    assert (done["made_by"], done["own_words"], done["short"]) == (
        "qwen3.8-27b on Groq", None, False,
    )  # fmt: skip
    assert [step["title"] for step in done["steps"]] == WATCHED
    assert done["in_doubt"] == done["could_be_plainer"] == 0
    # The one from before is still there, and nobody asked a model.
    assert done["before"] and groq.call_count == asked
    approved = await mira.done("POST", f"/texts/{done['id']}/approve")
    assert approved["status"] == "approved"


async def test_in_the_tone_they_pick(app: FastAPI, client: httpx.AsyncClient) -> None:
    for take in (PLAIN, Take("own"), Take("own", "work"), Take("formal")):
        await record_it(app, take)
    mira = await visit(client)
    texts = await mira.texts()
    # She has written enough herself for a letter that sounds like her.
    assert (texts["usual_tone"], texts["has_own_tone"]) == ("own", True)
    assert {"tone": "formal", "opens": "them"} in texts["recorded"]["takes"]

    async def watched(**wanted: Any) -> Any:
        return (await mira.states(**wanted))[-1]

    own = await watched(tone="own")
    assert (own["tone"], own["opens"], own["in_doubt"], own["could_be_plainer"]) == (
        "own", "them", 0, 0,
    )  # fmt: skip
    assert own["body"].startswith("Hi Kaarnavene team,") and "Best wishes,\nMira" in own["body"]
    formal = await watched(tone="formal")
    assert "Yours sincerely" in formal["body"] and "I would like to start" in formal["body"]
    assert formal["before"]["tone"] == "own"
    # Nobody asked a model, so there are as many letters left as before.
    assert (await mira.texts())["letters_left"] == DAILY_LIMITS["write_letter"]
    # What isn't recorded is played in a way that is.
    assert (await watched(tone="lively"))["tone"] == "plain"
    assert (await watched(tone="formal", opens="work"))["opens"] == "them"
    # Two of them, when there are two.
    both = await watched(tone="own", two=True)
    assert (both["opens"], both["before"]["opens"]) == ("work", "them")
    assert (await watched(tone="formal", two=True))["opens"] == "them"


async def test_enough_of_them_for_a_day(
    app: FastAPI, client: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    for take in (PLAIN, Take("plain", "work")):
        await record_it(app, take)
    monkeypatch.setitem(DAILY_LIMITS, "watch_letter", 3)
    mira = await visit(client)
    # There's only one left for the second pair.
    assert (await mira.states(two=True))[-1]["opens"] == "work"
    assert (await mira.states(two=True))[-1]["opens"] == "them"
    refused = await mira.ask("POST", f"/applications/{mira.application}/letter", two=True)
    assert code(refused) == (429, "daily_limit")
    assert "watched 3 letters" in refused.json()["error"]["message"]


async def test_the_checks_go_by_what_the_profile_says_now(
    app: FastAPI, client: httpx.AsyncClient
) -> None:
    await record_it(app)
    mira = await visit(client)
    await mira.done("PUT", "/profile/items/experience", items=[])
    letter_now = (await mira.states(short=False))[-1]
    assert letter_now["body"] == WHOLE and letter_now["in_doubt"] > 2


async def test_there_is_one_letter_to_watch(app: FastAPI, client: httpx.AsyncClient) -> None:
    mira = await visit(client)
    assert (await mira.texts())["recorded"] is None
    refused = await mira.ask("POST", f"/applications/{mira.application}/letter", short=False)
    assert code(refused) == (403, "demo")

    await record_it(app)
    other = await applied_to(mira, WIND.company)
    refused = await mira.ask("POST", f"/applications/{other}/letter", short=False)
    assert code(refused) == (403, "demo") and FOR in refused.json()["error"]["message"]
    # The page for the other job says where to find it.
    there = await mira.done("GET", f"/applications/{other}/texts")
    assert there["recorded"]["application_id"] == mira.application


async def test_people_can_follow_it(monkeypatch: pytest.MonkeyPatch) -> None:
    for name, seconds in (("WORKS", 1), ("WORKS_AT_MOST", 3), ("READS", 2)):
        monkeypatch.setattr(letter, name, seconds)
    begun, over = Step("read", "Reading the ad"), Step("read", "Read the ad", "done")
    pause = letter._pause  # pyright: ignore[reportPrivateUsage]
    assert pause([begun], 0) == 0
    # There's time to read what came of a step before the next one begins.
    assert pause([over, begun], 0) == 2
    assert (pause([over], 5), pause([over], 1700), pause([over], 14_000)) == (1, 1.7, 3)
