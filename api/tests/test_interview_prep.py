"""Getting ready for an interview, as a person sees it: questions, notes, practice, and the page
for the day."""

import io
import json
import uuid
from collections.abc import AsyncIterator, Iterator
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
import pypdfium2 as pdfium
import pytest
import respx
from fastapi import FastAPI
from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from landswell.core.config import Settings
from landswell.db.models import Application, InterviewPrep, InterviewQuestion, ModelCall, Task
from landswell.interviews.store import MAX_QUESTIONS, MAX_TRIES, PREPARE
from landswell.interviews.topics import likely_questions
from landswell.interviews.wording import word_them
from landswell.jobs import refresh
from landswell.llm.router import NoModelAvailable
from landswell.tasks.tick import run_tick
from tests.agent_helpers import PIPELINES, SAUNAS, Opening, set_up
from tests.conftest import TokenFactory, auth
from tests.cv_helpers import CLOUDFLARE, GROQ, model_reply
from tests.letter_helpers import BUSY, code, draft
from tests.tailor_helpers import sides
from tests.test_applications import Board

pytestmark = [pytest.mark.db, pytest.mark.usefixtures("db")]

HEAR = "https://api.groq.com/openai/v1/audio/transcriptions"
HEAR_ELSEWHERE = (
    "https://api.cloudflare.com/client/v4/accounts/test-account/ai/run/"
    "@cf/openai/whisper-large-v3-turbo"
)
A_RECORDING = b"\x1a\x45\xdf\xa3" + b"\x00" * 400
OPENING = "Tell us about yourself."
TOLD = (
    "I build data pipelines in Python and Spark. In my last job the reports came too late every "
    "morning, because one job read everything again. I split it by day and tested it for a week, "
    "and in the end the reports were there at six. Now I look for a team like yours."
)


@pytest.fixture
def user_id() -> uuid.UUID:
    return uuid.uuid4()


@pytest.fixture
async def ids(app: FastAPI, user_id: uuid.UUID) -> dict[Opening, int]:
    return await set_up(app, user_id)


@pytest.fixture
def board(
    client: httpx.AsyncClient, app: FastAPI, make_token: TokenFactory, user_id: uuid.UUID
) -> Board:
    return Board(client, app, auth(make_token(user_id=user_id)))


@pytest.fixture
async def session(app: FastAPI) -> AsyncIterator[AsyncSession]:
    async with app.state.sessionmaker() as session:
        yield session


@pytest.fixture(autouse=True)
def net() -> Iterator[respx.MockRouter]:
    """Every model is busy unless a test says otherwise."""
    with respx.mock(assert_all_called=False) as router:
        for address in (GROQ, CLOUDFLARE, HEAR, HEAR_ELSEWHERE):
            router.post(address).mock(return_value=BUSY)
        router.route().mock(return_value=httpx.Response(404))
        yield router


async def done(board: Board, method: str, path: str, status: int = 200, **body: Any) -> Any:
    response = await board.ask(method, path, **body)
    assert response.status_code == status, response.text
    return response.json() if response.content else None


async def prepared(board: Board, job_id: int) -> tuple[str, Any]:
    """The questions for this job. Afterwards the models have had their rest."""
    application = await board.save(job_id)
    found = await done(board, "POST", f"/applications/{application}/preparation")
    await change(board, delete(ModelCall))
    return application, found


async def change(board: Board, *statements: Any) -> None:
    async with board.app.state.sessionmaker() as session:
        for statement in statements:
            await session.execute(statement)
        await session.commit()


async def used(board: Board, what: str) -> int:
    shares = (await board.get("/me/shares"))["shares"]
    return next(each["a_day"] - each["left"] for each in shares if each["what"] == what)


def about(found: Any, topic: str) -> list[Any]:
    return [each for each in found["questions"] if each["topic"] == topic]


def all_texts(found: Any) -> list[str]:
    return [each["question"] for each in found["questions"]]


# Putting them together


async def test_nothing_is_there_before_someone_asks(board: Board, ids: dict[Opening, int]) -> None:
    application = await board.save(ids[PIPELINES])
    found = await board.get(f"/applications/{application}/preparation")
    assert found["status"] == "none"
    assert found["questions"] == found["for_them"] == []
    # The page for the day doesn't need any questions.
    assert found["points"]
    assert not (await board.get("/applications"))["items"][0]["started"]


async def test_the_rules_are_enough(board: Board, ids: dict[Opening, int]) -> None:
    """All models are busy, so the questions stay in plain words, and the page says why."""
    application, found = await prepared(board, ids[SAUNAS])
    assert (found["status"], found["problem"], found["made_by"]) == ("ready", "models_busy", None)
    assert found["retry_at"]
    assert found["questions"][0]["question"] == OPENING
    [gap] = about(found, "gap")
    assert gap["question"] == "Have you worked with Kubernetes?"
    assert gap["why"] == {"text": "Kubernetes", "where": "Must have"}
    assert gap["outline"][0]["kind"] == "say"
    assert len(found["for_them"]) >= 5
    assert [each["chosen"] for each in found["for_them"]].count(True) == 3
    assert found["gap"].startswith("I haven't worked with Kubernetes yet")
    # Nothing came of the models, so it doesn't count.
    assert await used(board, "prepare_interview") == 0
    assert (await board.get("/applications"))["items"][0]["started"]
    # Looking again changes nothing.
    assert (await board.get(f"/applications/{application}/preparation")) == found


async def test_a_model_words_them_for_the_job(
    board: Board, ids: dict[Opening, int], net: respx.MockRouter
) -> None:
    said = "You built pipelines in Python and Spark. Which one gave you the most trouble?"

    def answer(request: httpx.Request) -> httpx.Response:
        asked = json.loads(request.content)["messages"][1]["content"]
        numbers = [
            int(line.split(".")[0]) for line in asked.splitlines() if "something like this" in line
        ]
        questions = [{"number": at, "question": said, "next": "Why that one?"} for at in numbers]
        return model_reply({"questions": questions})

    groq = net.post(GROQ).mock(side_effect=answer)
    _, found = await prepared(board, ids[PIPELINES])
    assert found["made_by"] == "qwen3.8-27b on Groq"
    assert found["problem"] is None
    [work] = about(found, "work")
    assert (work["question"], work["then_ask"]) == (said, "Why that one?")
    # The reason stays the ad's own line.
    assert work["why"] == {
        "text": "Keep the booking service of a ferry line running", "where": "The work"
    }  # fmt: skip
    sent = groq.calls.last.request.content.decode()
    assert "Test Person" not in sent and "earn" not in sent.split("WHAT YOU WANT")[1]
    assert await used(board, "prepare_interview") == 1


async def test_a_model_words_what_the_rules_ask(
    session: AsyncSession, settings: Settings, net: respx.MockRouter
) -> None:
    both = sides()
    asked = likely_questions(both)
    at = next(number for number, each in enumerate(asked, 1) if each.topic == "work")
    said = "You run the nightly pipelines at Kuura Retail. What happens when one of them fails?"
    worded = {"number": at, "question": said, "next": "Who gets the call?"}
    groq = net.post(GROQ).mock(return_value=model_reply({"questions": [worded]}))
    found = await word_them(session, settings, asked, both, user_id=None)
    assert found.asked[at - 1].question == said
    sent = groq.calls.last.request.content.decode()
    assert "Airflow pipelines" in sent and "Tulva runs card payments" in sent
    for private in ("Mira", "Lind", "mira@example.com", "earn?", "When could you start"):
        assert private not in sent


async def test_without_a_model_the_plain_ones_stay(
    session: AsyncSession, settings: Settings
) -> None:
    both = sides()
    with pytest.raises(NoModelAvailable):
        await word_them(session, settings, likely_questions(both), both, user_id=None)


async def test_the_next_talk_decides_what_comes_first(
    board: Board, ids: dict[Opening, int]
) -> None:
    application, first = await prepared(board, ids[SAUNAS])
    assert first["focus"] is None
    day = (datetime.now(UTC).date() + timedelta(days=3)).isoformat()
    path = f"/applications/{application}/interviews"
    await done(board, "POST", path, 201, name="Technical interview", on=day, at="13:00")
    found = await board.get(f"/applications/{application}/preparation")
    assert found["focus"] == "technical"
    assert found["questions"][0]["topic"] == "work"
    assert sorted(all_texts(found)) == sorted(all_texts(first))


async def test_it_is_ready_before_anyone_looks(
    app: FastAPI,
    board: Board,
    ids: dict[Opening, int],
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(refresh, "WATCHLIST", ())
    await change(board, delete(Task).where(Task.kind != PREPARE))
    application = await board.save(ids[SAUNAS])
    day = (datetime.now(UTC).date() + timedelta(days=3)).isoformat()
    await done(
        board, "POST", f"/applications/{application}/interviews", 201, name="First call", on=day
    )
    await run_tick(app.state.sessionmaker, settings=settings, budget_seconds=5)
    found = await board.get(f"/applications/{application}/preparation")
    assert found["status"] == "ready"
    assert found["focus"] == "first"


# Making them again


async def test_what_someone_has_touched_stays(board: Board, ids: dict[Opening, int]) -> None:
    application, found = await prepared(board, ids[SAUNAS])
    opening, gap = found["questions"][0], about(found, "gap")[0]
    await done(board, "PATCH", f"/interviews/questions/{opening['id']}", notes="Start with Spark.")
    await done(board, "PATCH", f"/interviews/questions/{gap['id']}", ready=True)
    path = f"/applications/{application}/preparation"
    own = await done(board, "POST", f"{path}/questions", 201, question="Why did you leave Acme?")
    for_them = found["for_them"]
    dropped = next(each for each in for_them if each["chosen"])
    await done(board, "PATCH", f"/interviews/questions/{dropped['id']}", chosen=False)

    again = await done(board, "POST", path)
    ids_now = {each["id"] for each in (*again["questions"], *again["for_them"])}
    assert {opening["id"], gap["id"], own["id"], dropped["id"]} <= ids_now
    assert again["questions"][0]["id"] == own["id"]
    # Each question once, and the rest made new.
    assert sorted(all_texts(again)) == sorted([*all_texts(found), "Why did you leave Acme?"])
    assert sorted(each["question"] for each in again["for_them"]) == sorted(
        each["question"] for each in for_them
    )
    assert found["questions"][2]["id"] not in ids_now
    kept = next(each for each in again["for_them"] if each["id"] == dropped["id"])
    assert not kept["chosen"]


async def test_only_one_at_a_time(
    board: Board, ids: dict[Opening, int], session: AsyncSession
) -> None:
    application, _ = await prepared(board, ids[SAUNAS])
    path = f"/applications/{application}/preparation"
    await session.execute(update(InterviewPrep).values(status="writing"))
    await session.commit()
    assert (await board.get(path))["status"] == "writing"
    assert code(await board.ask("POST", path)) == (409, "still_writing")
    # The server it ran on is gone.
    long_ago = datetime.now(UTC) - timedelta(minutes=5)
    await session.execute(update(InterviewPrep).values(updated_at=long_ago))
    await session.commit()
    found = await board.get(path)
    assert (found["status"], found["problem"]) == ("ready", "broke_off")
    assert (await done(board, "POST", path))["status"] == "ready"


# From one application to the next


async def test_notes_help_with_the_next_job(board: Board, ids: dict[Opening, int]) -> None:
    _, first = await prepared(board, ids[SAUNAS])
    path = f"/interviews/questions/{first['questions'][0]['id']}"
    await done(board, "PATCH", path, notes="Start with the reports.")
    _, second = await prepared(board, ids[PIPELINES])
    helps = second["questions"][0]["outline"][0]
    assert helps == {
        "kind": "yours", "label": "What you wrote down for Borealis",
        "text": "Start with the reports.", "where": None,
    }  # fmt: skip


async def test_what_they_really_asked_comes_back(board: Board, ids: dict[Opening, int]) -> None:
    application, _ = await prepared(board, ids[SAUNAS])
    path = f"/applications/{application}/preparation/questions"
    for question in (
        "How do you test a pipeline?",
        "Why Borealis?",
        "What would you like to earn?",
    ):
        await done(board, "POST", path, 201, question=question, asked=True)
    _, second = await prepared(board, ids[PIPELINES])
    [own] = about(second, "own")
    assert own["question"] == "How do you test a pipeline?"
    assert own["why"] == {"text": "Borealis asked you this.", "where": None}


async def test_what_someone_told_a_form(board: Board, ids: dict[Opening, int]) -> None:
    """The salary they've named once is what they'd say here too."""
    other = await board.save(ids[SAUNAS])
    text = await done(
        board, "POST", f"/applications/{other}/answers", question="What are your salary wishes?"
    )
    await done(board, "PUT", f"/texts/{text['id']}", body="4,600 euros a month.")
    _, found = await prepared(board, ids[PIPELINES])
    salary = about(found, "practical")[0]
    assert salary["outline"][0] == {
        "kind": "yours", "label": "What you told Borealis",
        "text": "4,600 euros a month.", "where": None,
    }  # fmt: skip
    assert not salary["can_practise"]


# One question


async def test_changing_a_question(board: Board, ids: dict[Opening, int]) -> None:
    application, found = await prepared(board, ids[SAUNAS])
    theirs = found["questions"][0]["id"]
    response = await board.ask("PATCH", f"/interviews/questions/{theirs}", question="Who are you?")
    assert code(response) == (409, "not_yours")
    path = f"/applications/{application}/preparation/questions"
    own = await done(board, "POST", path, 201, question="Do you like ferries?", for_them=True)
    assert (own["topic"], own["chosen"], own["why"]) == ("for_them", True, None)
    changed = await done(
        board, "PATCH", f"/interviews/questions/{own['id']}", question="Which ferry is the oldest?"
    )
    assert changed["question"] == "Which ferry is the oldest?"
    await done(board, "DELETE", f"/interviews/questions/{own['id']}", 204)
    again = await board.get(f"/applications/{application}/preparation")
    assert own["id"] not in [each["id"] for each in again["for_them"]]


async def test_a_question_of_ones_own_finds_what_helps(
    board: Board, ids: dict[Opening, int]
) -> None:
    application = await board.save(ids[SAUNAS])
    path = f"/applications/{application}/preparation/questions"
    own = await done(board, "POST", path, 201, question="How do you use Spark?")
    assert own["outline"][0]["kind"] == "profile"
    assert "Spark" in own["outline"][0]["text"]
    # The questions that are likely to come up are still to be put together.
    path = f"/applications/{application}/preparation"
    assert (await board.get(path))["status"] == "none"
    found = await done(board, "POST", path)
    assert found["status"] == "ready"
    assert next(each["id"] for each in found["questions"]) == own["id"]


async def test_there_is_room_for_so_many(
    board: Board, ids: dict[Opening, int], session: AsyncSession
) -> None:
    application = await board.save(ids[SAUNAS])
    session.add_all(
        InterviewQuestion(
            application_id=uuid.UUID(application), position=at, topic="own", question=f"Is it {at}?"
        )
        for at in range(MAX_QUESTIONS)
    )
    await session.commit()
    path = f"/applications/{application}/preparation/questions"
    assert code(await board.ask("POST", path, question="One more?")) == (409, "too_many_questions")


async def test_the_same_question_is_there_once(board: Board, ids: dict[Opening, int]) -> None:
    application, before = await prepared(board, ids[PIPELINES])
    asked = await done(
        board, "POST", f"/applications/{application}/preparation/questions", 201,
        question="Tell us a bit about yourself", asked=True,
    )  # fmt: skip
    assert (asked["topic"], asked["question"], asked["asked"]) == ("opening", OPENING, True)
    ours = before["for_them"][-1]
    again = await done(
        board, "POST", f"/applications/{application}/preparation/questions", 201,
        question=ours["question"].lower(), for_them=True,
    )  # fmt: skip
    assert (again["id"], ours["chosen"], again["chosen"]) == (ours["id"], False, True)
    # What they ask and what the person asks are two lists.
    other = await done(
        board, "POST", f"/applications/{application}/preparation/questions", 201,
        question=ours["question"],
    )  # fmt: skip
    assert other["topic"] == "own"
    after = await board.get(f"/applications/{application}/preparation")
    assert len(after["questions"]) == len(before["questions"]) + 1
    assert len(after["for_them"]) == len(before["for_them"])


async def test_other_peoples_questions(
    board: Board,
    ids: dict[Opening, int],
    client: httpx.AsyncClient,
    app: FastAPI,
    make_token: TokenFactory,
) -> None:
    application, found = await prepared(board, ids[SAUNAS])
    question = found["questions"][0]["id"]
    tried = await done(board, "POST", f"/interviews/questions/{question}/tries", 201, answer=TOLD)
    other = Board(client, app, auth(make_token(user_id=uuid.uuid4())))
    for method, path, body in (
        ("GET", f"/applications/{application}/preparation", {}),
        ("POST", f"/applications/{application}/preparation", {}),
        ("PATCH", f"/applications/{application}/preparation", {"points": ["Mine"]}),
        ("GET", f"/applications/{application}/preparation/pdf", {}),
        ("POST", f"/applications/{application}/preparation/questions", {"question": "Mine?"}),
        ("PATCH", f"/interviews/questions/{question}", {"notes": "Mine"}),
        ("DELETE", f"/interviews/questions/{question}", {}),
        ("POST", f"/interviews/questions/{question}/tries", {"answer": "Mine"}),
        ("POST", f"/interviews/questions/{question}/example", {}),
        ("DELETE", f"/interviews/tries/{tried['id']}", {}),
    ):
        response = await other.ask(method, path, **body)
        assert response.status_code == 404, (method, path)


# One way to say it


async def test_one_way_to_say_it(
    board: Board, ids: dict[Opening, int], net: respx.MockRouter
) -> None:
    application, found = await prepared(board, ids[SAUNAS])
    groq = net.post(GROQ).mock(
        return_value=draft(
            ["I build pipelines in Python and Spark.", "Before that I wrote dbt models."]
        )
    )
    path = f"/interviews/questions/{found['questions'][0]['id']}/example"
    said = await done(board, "POST", path)
    assert said["text"] == "I build pipelines in Python and Spark. Before that I wrote dbt models."
    assert (said["doubts"], said["asks"]) == ([], None)
    assert "say out loud" in groq.calls.last.request.content.decode()
    # It isn't kept, and it costs one of the day's answers.
    again = await board.get(f"/applications/{application}/preparation")
    assert again["questions"][0]["notes"] == ""


async def test_a_story_starts_with_the_person(
    board: Board, ids: dict[Opening, int], net: respx.MockRouter
) -> None:
    """Nobody's profile has a quarrel on it. With their notes, a model can tell it."""
    _, found = await prepared(board, ids[SAUNAS])
    story = next(each for each in about(found, "story") if "disagreed" in each["question"])
    path = f"/interviews/questions/{story['id']}"
    said = await done(board, "POST", f"{path}/example")
    assert said["text"] == "" and said["asks"].startswith("What was it about")
    await done(
        board, "PATCH", path, notes="A colleague wanted to move everything to Spark at once."
    )
    groq = net.post(GROQ).mock(
        return_value=draft(["A colleague wanted to move everything to Spark at once."])
    )
    said = await done(board, "POST", f"{path}/example")
    assert said["text"].startswith("A colleague wanted")
    assert "Said about this job: A colleague" in groq.calls.last.request.content.decode()


async def test_only_the_person_can_say_what_they_want_to_earn(
    board: Board, ids: dict[Opening, int], net: respx.MockRouter
) -> None:
    _, found = await prepared(board, ids[SAUNAS])
    groq = net.post(GROQ).mock(return_value=draft(["4,000 euros."]))
    before = groq.call_count
    salary = about(found, "practical")[0]["id"]
    for path in (
        f"/interviews/questions/{salary}/example",
        f"/interviews/questions/{salary}/tries",
    ):
        assert code(await board.ask("POST", path, answer="4,000 euros a month.")) == (
            409,
            "only_you",
        )
    assert groq.call_count == before


# Practice


async def test_an_answer_and_what_to_make_of_it(
    board: Board, ids: dict[Opening, int], net: respx.MockRouter
) -> None:
    _, found = await prepared(board, ids[SAUNAS])
    path = f"/interviews/questions/{found['questions'][0]['id']}"
    plain = await done(board, "POST", f"{path}/tries", 201, answer=TOLD)
    assert plain["made_by"] is None
    assert [each["kind"] for each in plain["remarks"]] == ["time"]
    assert plain["next_question"] == "What made you apply for this job?"

    await change(board, delete(ModelCall))
    net.post(GROQ).mock(
        return_value=model_reply(
            {
                "quote": "the reports were there at six",
                "works": "It says what your work meant to the people who read the reports.",
                "change": "Say sooner that the reports came too late.",
                "next": "How did you split the job by day?",
            }
        )
    )
    tried = await done(
        board, "POST", f"{path}/tries", 201, answer=TOLD, seconds=52,
        asked="What made you apply for this job?",
    )  # fmt: skip
    assert tried["asked"] == "What made you apply for this job?"
    assert tried["remarks"][0]["text"] == "That took 52 seconds, which is a good length."
    assert tried["remarks"][1] == {
        "kind": "works", "quote": "the reports were there at six",
        "text": "It says what your work meant to the people who read the reports.",
    }  # fmt: skip
    assert tried["next_question"] == "How did you split the job by day?"
    assert tried["made_by"] == "qwen3.8-27b on Groq"

    [application] = (await board.get("/applications"))["items"]
    now = await board.get(f"/applications/{application['id']}/preparation")
    assert [each["id"] for each in now["questions"][0]["tries"]] == [plain["id"], tried["id"]]
    assert now["practice_left"] == now["practice_a_day"] - 2
    await done(board, "DELETE", f"/interviews/tries/{plain['id']}", 204)
    now = await board.get(f"/applications/{application['id']}/preparation")
    assert [each["id"] for each in now["questions"][0]["tries"]] == [tried["id"]]


async def test_only_the_last_tries_stay(
    board: Board, ids: dict[Opening, int], net: respx.MockRouter
) -> None:
    application, found = await prepared(board, ids[SAUNAS])
    path = f"/interviews/questions/{found['questions'][0]['id']}/tries"
    for number in range(MAX_TRIES + 2):
        await done(board, "POST", path, 201, answer=f"Try number {number}.")
    now = await board.get(f"/applications/{application}/preparation")
    kept = [each["answer"] for each in now["questions"][0]["tries"]]
    assert len(kept) == MAX_TRIES
    assert (kept[0], kept[-1]) == ("Try number 2.", f"Try number {MAX_TRIES + 1}.")


async def send(board: Board, question: str, data: bytes) -> httpx.Response:
    return await board.client.post(
        f"/interviews/questions/{question}/heard",
        files={"recording": ("answer.webm", io.BytesIO(data), "audio/webm")},
        headers=board.headers,
    )


async def test_an_answer_said_aloud(
    board: Board, ids: dict[Opening, int], net: respx.MockRouter, session: AsyncSession
) -> None:
    _, found = await prepared(board, ids[SAUNAS])
    question = found["questions"][0]["id"]
    groq = net.post(HEAR).mock(
        return_value=httpx.Response(
            200,
            json={
                "text": " I build data pipelines.",
                "duration": 7.6,
                "segments": [
                    {
                        "text": " I build data pipelines.",
                        "no_speech_prob": 0.01,
                        "avg_logprob": -0.2,
                    }
                ],
            },
        )
    )
    response = await send(board, question, A_RECORDING)
    assert response.json() == {"text": "I build data pipelines.", "seconds": 8}
    sent = groq.calls.last.request.content
    assert b'name="model"\r\n\r\nwhisper-large-v3\r\n' in sent
    assert b'filename="answer.webm"' in sent and b"Test Person" not in sent
    call = await session.scalar(select(ModelCall).where(ModelCall.purpose == "hear_answer"))
    assert call and (call.model, call.status) == ("whisper-large-v3", "ok")


async def test_when_groq_is_busy_someone_else_listens(
    board: Board, ids: dict[Opening, int], net: respx.MockRouter
) -> None:
    _, found = await prepared(board, ids[SAUNAS])
    question = found["questions"][0]["id"]
    heard = {"result": {"text": "I like ferries.", "segments": [{"text": "I like ferries."}],
                        "transcription_info": {"duration": 3.2}}}  # fmt: skip
    net.post(HEAR_ELSEWHERE).mock(return_value=httpx.Response(200, json=heard))
    response = await send(board, question, A_RECORDING)
    assert response.json() == {"text": "I like ferries.", "seconds": 3}


async def test_what_cant_be_heard(
    board: Board, ids: dict[Opening, int], net: respx.MockRouter
) -> None:
    _, found = await prepared(board, ids[SAUNAS])
    question = found["questions"][0]["id"]
    assert code(await send(board, question, b"MZ\x90 a program")) == (422, "not_a_recording")
    assert code(await send(board, question, b"\x00" * 4_000_001)) == (422, "file_too_large")
    silence = {"text": "Thank you.", "duration": 3, "segments": [
        {"text": "Thank you.", "no_speech_prob": 0.9, "avg_logprob": -1.1}]}  # fmt: skip
    net.post(HEAR).mock(return_value=httpx.Response(200, json=silence))
    assert code(await send(board, question, A_RECORDING)) == (422, "nothing_heard")
    net.post(HEAR).mock(return_value=BUSY)
    assert code(await send(board, question, A_RECORDING)) == (503, "models_busy")
    # None of these counts.
    assert await used(board, "hear_answer") == 0


# The page for the day


def text_of(pdf: bytes) -> tuple[int, str]:
    document = pdfium.PdfDocument(pdf)
    pages = [page.get_textpage().get_text_bounded() for page in document]
    return len(pages), "\n".join(pages)


async def test_the_page_for_the_day(
    board: Board, ids: dict[Opening, int], client: httpx.AsyncClient
) -> None:
    application, found = await prepared(board, ids[SAUNAS])
    day = datetime.now(UTC).date() + timedelta(days=3)
    await done(
        board, "POST", f"/applications/{application}/interviews", 201,
        name="Technical interview", on=day.isoformat(), at="13:00", minutes=60, kind="video",
        place="https://teams.microsoft.com/l/meetup-join/19%3ameeting_abc", people=["Petra Salo"],
        notes="Meeting ID: 123 456",
    )  # fmt: skip
    path = f"/applications/{application}/preparation"
    own = await done(board, "PATCH", path, points=["I make slow things fast", "I ask first"])
    assert own["own_points"] and [each["text"] for each in own["points"]][1] == "I ask first"
    await done(
        board, "PATCH", f"/interviews/questions/{found['questions'][0]['id']}", notes="Reports at 6"
    )
    response = await client.get(f"{path}/pdf", headers=board.headers)
    assert response.status_code == 200, response.text
    assert f"interview-Borealis-{day:%-d-%B}.pdf" in response.headers[
        "content-disposition"
    ].replace("Interview", "interview")
    pages, text = text_of(response.content)
    assert pages == 1
    words = " ".join(text.split())
    for said in (
        "Interview at Borealis", "Technical interview", f"{day:%A %-d %B %Y}, 13:00 to 14:00",
        "Microsoft Teams", "Petra Salo", "Meeting ID: 123 456", "I make slow things fast",
        "I haven't worked with Kubernetes yet", "What to ask them", "Reports at 6",
    ):  # fmt: skip
        assert said in words.replace("\u2019", "'"), said
    back = await done(board, "PATCH", path, points=None)
    assert not back["own_points"] and back["points"] == found["points"]


async def test_the_page_without_a_date(
    board: Board, ids: dict[Opening, int], client: httpx.AsyncClient
) -> None:
    application = await board.save(ids[PIPELINES])
    path = f"/applications/{application}/preparation/pdf"
    response = await client.get(path, headers=board.headers)
    pages, text = text_of(response.content)
    assert pages == 1
    assert "What to get across" in text


# Gone with the application


async def test_it_goes_with_the_application(
    board: Board, ids: dict[Opening, int], session: AsyncSession
) -> None:
    application, _ = await prepared(board, ids[SAUNAS])
    row = await session.get_one(Application, uuid.UUID(application))
    await session.delete(row)
    await session.commit()
    assert not (await session.scalars(select(InterviewQuestion))).all()
