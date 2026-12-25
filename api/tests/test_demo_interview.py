"""Mira's next interview in the demo: how the models' part in it is recorded, when that's done
again, and what visitors find on their boards."""

import json
import re
from collections.abc import Iterator
from datetime import UTC, date, datetime, timedelta
from typing import Any

import httpx
import pytest
import respx
from fastapi import FastAPI
from sqlalchemy import func, select

from landswell.api import demo as route
from landswell.core.limits import Limiter
from landswell.db.models import (
    DemoRun,
    DemoVisitor,
    InterviewQuestion,
    InterviewTry,
)
from landswell.demo import interview
from landswell.demo.interview import FOR, GOAL, is_due, record_interview
from landswell.demo.reel import NotKept
from landswell.demo.stage import ZONE, set_the_stage
from landswell.demo.story import BOARD, CLINICS, VANS
from landswell.llm.router import NoModelAvailable
from tests.agent_helpers import SAUNAS, add_openings
from tests.conftest import auth
from tests.cv_helpers import CLOUDFLARE, GROQ, model_reply
from tests.letter_helpers import BUSY, code
from tests.letter_helpers import Letters as Browser

pytestmark = pytest.mark.db

HEAR = "https://api.groq.com/openai/v1/audio/transcriptions"
OPENING, MAP, *_ = BOARD[VANS].rehearsed
SPOKEN = OPENING.tries[0]
# What it's about, and how the model would ask that.
IN_ITS_WORDS = {
    "THE AD: Develop our route": "What have you built in Python that comes closest to a route?",
    "THE AD: Make the map": "Our map is slow. What did you last make faster, and how?",
    "used PostgreSQL,": "What do you use PostgreSQL for at Saunavuoro?",
    "used FastAPI,": "How did you come to use FastAPI for the booking service?",
}
ABOUT_THE_MAP = IN_ITS_WORDS["THE AD: Make the map"]
NEXT = "What would you do differently today?"
COACHED = {
    "quote": "people pressed the button twice",
    "works": "It shows at once why it mattered to them.",
    "change": "Say what you looked at first, before you talk about the index.",
    "next": "How did you know it would hold on a busy evening?",
}


@pytest.fixture(autouse=True)
async def stage(db: None, app: FastAPI, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(route, "_copies", Limiter(100, 60))
    async with app.state.sessionmaker() as session:
        await add_openings(session, SAUNAS)
        await set_the_stage(session, datetime.now(ZONE).date())
        await session.commit()


class Models:
    """The one that words questions and the one that listens to answers, and what they heard."""

    def __init__(self, ear: respx.Route) -> None:
        self.ear = ear
        self.words = IN_ITS_WORDS
        self.coached: Any = COACHED
        self.asked: list[str] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        said = json.loads(request.content)["messages"][-1]["content"]
        self.asked.append(said)
        if "WHAT YOU WANT TO FIND OUT" not in said:
            return (
                self.coached
                if isinstance(self.coached, httpx.Response)
                else model_reply(self.coached)
            )
        questions: list[dict[str, Any]] = []
        for number, about in re.findall(r"^(\d+)\. (.+(?:\n   .+)*)", said, re.MULTILINE):
            question = next((new for old, new in self.words.items() if old in about), None)
            if question:
                questions.append({"number": int(number), "question": question, "next": NEXT})
        return model_reply({"questions": questions})


@pytest.fixture(autouse=True)
def models() -> Iterator[Models]:
    with respx.mock(assert_all_called=False) as net:
        models = Models(net.post(HEAR).mock(return_value=heard(SPOKEN.text)))
        net.post(CLOUDFLARE).mock(return_value=BUSY)
        net.post(GROQ).mock(side_effect=models)
        yield models


def heard(text: str, seconds: float = 30.8) -> httpx.Response:
    passage = {"text": text, "no_speech_prob": 0.01, "avg_logprob": -0.1}
    return httpx.Response(200, json={"text": text, "duration": seconds, "segments": [passage]})


async def record_it(app: FastAPI) -> None:
    await record_interview(app.state.sessionmaker, app.state.settings)


async def due(app: FastAPI, now: datetime | None = None) -> bool:
    async with app.state.sessionmaker() as session:
        return await is_due(session, now)


async def visit(client: httpx.AsyncClient) -> tuple[Browser, dict[str, Any]]:
    """Someone who opens the demo, and Mira's application with the interview on it."""
    response = await client.post("/demo")
    assert response.status_code == 200, response.text
    browser = Browser(client, auth(response.json()["token"]))
    board = (await browser.done("GET", "/applications"))["items"]
    [found] = [each for each in board if each["job"]["company"]["name"] == FOR]
    browser.application = found["id"]
    return browser, found


async def pack(browser: Browser) -> Any:
    return await browser.done("GET", f"/applications/{browser.application}/preparation")


def about(found: Any, words: str) -> Any:
    [one] = [
        each
        for each in [*found["questions"], *found["for_them"]]
        if words in each["question"] or (each["why"] and words in each["why"]["text"])
    ]
    return one


# What a visitor finds


async def test_her_interviews(client: httpx.AsyncClient) -> None:
    _, found = await visit(client)
    today = datetime.now(ZONE).date()
    coming = found["interview"]
    assert (coming["name"], coming["kind"], coming["at"]) == (
        "Technical interview", "video", "13:00",
    )  # fmt: skip
    assert today < date.fromisoformat(coming["on"]) <= today + timedelta(days=5)
    assert coming["people"] == ["Joonas Virta, works on the map", "Aino Salo, works on the map"]
    assert not coming["over"]


async def test_without_a_model_the_rules_do_it(client: httpx.AsyncClient, models: Models) -> None:
    mira, _ = await visit(client)
    found = await pack(mira)
    assert (found["status"], found["made_by"], found["focus"]) == ("ready", None, "technical")

    opening = about(found, "yourself")
    assert [each["answer"] for each in opening["tries"]] == [SPOKEN.text]
    assert {each["made_by"] for each in opening["tries"]} == {None}
    faster = about(found, "Make the map")
    assert faster["ready"] and "Query plan first" in faster["notes"]
    # The second one has the number that the first one lacked.
    first, newest = faster["tries"]
    assert "300 milliseconds" in newest["answer"]
    assert any("has a number" in each["text"] for each in first["remarks"])
    assert not any("has a number" in each["text"] for each in newest["remarks"])
    earn = about(found, "earn")
    assert earn["asked"] and earn["notes"].startswith("I told Petra 4,400.")
    assert about(found, "vans closest")["chosen"]
    # What another employer asked her comes back here.
    heard_before = about(found, "can't tell you")
    assert heard_before["why"]["text"] == f"{CLINICS.company} asked you this."
    assert models.asked == []


async def test_each_visitor_has_their_own(client: httpx.AsyncClient) -> None:
    one, _ = await visit(client)
    other, _ = await visit(client)
    mine, theirs = about(await pack(one), "Make the map"), about(await pack(other), "Make the map")
    assert mine["id"] != theirs["id"]
    assert {each["id"] for each in mine["tries"]}.isdisjoint(each["id"] for each in theirs["tries"])
    path = f"/interviews/questions/{mine['id']}"
    await one.done("PATCH", path, notes="Something else.")
    assert (await other.ask("PATCH", path, notes="Mine now.")).status_code == 404
    assert about(await pack(other), "Make the map")["notes"] == theirs["notes"]


async def test_a_visitor_practises(client: httpx.AsyncClient, models: Models) -> None:
    """The rules look at it. No model works for someone who's only looking around."""
    mira, _ = await visit(client)
    question = about(await pack(mira), "Make the map")
    said = (
        "I built the search for free times, and it took too long for people. I moved it to "
        "another table, tested it for a week, and in the end it was a lot faster than before."
    )
    path = f"/interviews/questions/{question['id']}/tries"
    response = await mira.ask("POST", path, answer=said)
    tried = response.json()
    assert response.status_code == 201, tried
    assert tried["made_by"] is None and tried["remarks"]
    assert len(about(await pack(mira), "Make the map")["tries"]) == 3
    refused = await mira.ask("POST", f"/interviews/questions/{question['id']}/example")
    assert code(refused) == (403, "demo")
    assert models.asked == []


# Recording


async def test_models_word_the_questions_once(
    app: FastAPI, client: httpx.AsyncClient, models: Models
) -> None:
    assert await due(app)
    before, _ = await visit(client)
    await record_it(app)
    assert not await due(app)
    async with app.state.sessionmaker() as session:
        kept = await session.get_one(DemoRun, GOAL)
        assert kept.models == ["qwen3.8-27b on Groq"]
        assert {each["question"] for each in kept.answer["questions"]} == set(IN_ITS_WORDS.values())
        assert [each["seconds"] for each in kept.answer["tries"]] == [31, None, None]
        # It was done on a copy that's gone. The visitor from before has theirs.
        assert await session.scalar(select(func.count()).select_from(DemoVisitor)) == 1

    asked = len(models.asked)
    mira, _ = await visit(client)
    found = await pack(mira)
    assert found["made_by"] == "qwen3.8-27b on Groq"
    faster = about(found, "Make the map")
    assert (faster["question"], faster["then_ask"]) == (ABOUT_THE_MAP, NEXT)
    first, newest = faster["tries"]
    assert (newest["made_by"], newest["next_question"]) == ("qwen3.8-27b on Groq", COACHED["next"])
    works = [each for each in newest["remarks"] if each["kind"] == "works"]
    assert [(each["quote"], each["text"]) for each in works] == [
        (COACHED["quote"], COACHED["works"])
    ]
    # She hadn't said that in her first answer.
    assert not [each for each in first["remarks"] if each["kind"] == "works"]
    assert about(found, "yourself")["tries"][0]["seconds"] == 31
    assert "What do you use PostgreSQL" not in json.dumps(await pack(before))

    # Putting them together again keeps the words, and still nobody asks a model.
    again = await mira.done("POST", f"/applications/{mira.application}/preparation")
    assert again["made_by"] == found["made_by"]
    assert about(again, "Make the map")["question"] == ABOUT_THE_MAP
    assert len(models.asked) == asked


async def test_a_new_day_keeps_the_words(app: FastAPI, client: httpx.AsyncClient) -> None:
    await record_it(app)
    async with app.state.sessionmaker() as session:
        await set_the_stage(session, datetime.now(ZONE).date() + timedelta(days=1))
        await session.commit()
        questions = select(func.count()).select_from(InterviewQuestion)
        assert await session.scalar(
            questions.where(InterviewQuestion.question == ABOUT_THE_MAP)
        ) == 1  # fmt: skip
        assert await session.scalar(
            select(func.count()).select_from(InterviewTry).where(InterviewTry.made_by.is_not(None))
        ) == 3  # fmt: skip


async def test_when_a_new_one_is_due(app: FastAPI, monkeypatch: pytest.MonkeyPatch) -> None:
    await record_it(app)
    assert await due(app, datetime.now(UTC) + timedelta(days=31))
    monkeypatch.setattr(interview, "INTERVIEW_VERSION", "another")
    assert await due(app)


async def test_only_a_good_one_is_kept(app: FastAPI, models: Models) -> None:
    models.words = {"THE AD: Make the map": ABOUT_THE_MAP}
    with pytest.raises(NotKept, match=r"^Only 1 in other words\."):
        await record_it(app)
    models.words = IN_ITS_WORDS
    praise = "That was a great answer."
    models.coached = {"quote": "", "works": "", "change": praise, "next": praise}
    with pytest.raises(NotKept, match=rf"^Nothing to say\. {praise} \(praise\)"):
        await record_it(app)
    models.coached = BUSY
    with pytest.raises(NoModelAvailable):
        await record_it(app)
    assert await due(app)


@pytest.mark.parametrize(
    ("said", "why"),
    [
        ("Thank you for watching.", "It heard nothing in the recording."),
        ("I'm a sailor in Turku, and I sell boats.", "It heard: I'm a sailor in Turku"),
    ],
)
async def test_the_recording_has_to_be_understood(
    app: FastAPI, models: Models, said: str, why: str
) -> None:
    models.ear.mock(return_value=heard(said))
    with pytest.raises(NotKept, match=why):
        await record_it(app)
