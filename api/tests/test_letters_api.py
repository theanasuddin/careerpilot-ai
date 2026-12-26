"""Letters in the API: writing one, settling its sentences, and approving it."""

import asyncio
import io
import json
import uuid
import zipfile
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta

import httpx
import pytest
import respx
from fastapi import FastAPI
from sqlalchemy import delete, func, select, update

from landswell.db.models import (
    ApplicationText,
    DailyUsage,
    InternalSetting,
    Job,
    ModelCall,
    Profile,
    ProfileItem,
)
from landswell.documents.extract import extract
from landswell.letters import store
from tests.agent_helpers import PIPELINES, Opening, set_up
from tests.conftest import TokenFactory, auth
from tests.cv_helpers import CLOUDFLARE, GROQ, model_reply
from tests.letter_helpers import BUSY, Letters, code, draft, fix, only_reads, sentence
from tests.voice_helpers import CHATTY

pytestmark = [pytest.mark.db, pytest.mark.usefixtures("db")]

# What someone who built pipelines in Python and Spark can say.
FIRST = "At Some Company I built pipelines in Python and Spark."
SECOND = "Before that I wrote dbt models, and I liked how much you could tell from them."
THIRD = "You ask for Python, SQL, Spark and Airflow, and those are the tools I work with."
LAST = "I could walk you through one of the pipelines, from the first line of code to the last."
LETTER = f"Dear Acme team,\n\n{FIRST} {SECOND}\n\n{THIRD} {LAST}\n\nKind regards,\nTest Person"
MADE_UP = "I led nine people there."
WORN_OUT = "I'm thrilled to work with Spark."


@pytest.fixture(autouse=True)
def models() -> Iterator[respx.Route]:
    """What Groq answers. Cloudflare only reads what others wrote."""
    with respx.mock:
        respx.post(CLOUDFLARE).mock(side_effect=only_reads())
        yield respx.post(GROQ)


@pytest.fixture
def user_id() -> uuid.UUID:
    return uuid.uuid4()


@pytest.fixture
async def ids(app: FastAPI, user_id: uuid.UUID) -> dict[Opening, int]:
    return await set_up(app, user_id, PIPELINES)


@pytest.fixture
async def letters(
    client: httpx.AsyncClient, make_token: TokenFactory, user_id: uuid.UUID, ids: dict[Opening, int]
) -> Letters:
    letters = Letters(client, auth(make_token(user_id=user_id)))
    saved = await letters.done("PUT", f"/jobs/{ids[PIPELINES]}/saved")
    letters.application = saved["id"]
    return letters


GOOD_DRAFT = draft([FIRST, SECOND], [THIRD, LAST])


async def test_watching_a_letter_being_written(
    letters: Letters, app: FastAPI, models: respx.Route
) -> None:
    async with app.state.sessionmaker() as session:
        await session.execute(update(Profile).values(phone="+358 40 999 8888"))
        await session.commit()
    models.mock(return_value=GOOD_DRAFT)
    before = await letters.texts()
    assert (before["letter"], before["can_write"]) == (None, True)
    assert (before["letters_left"], before["letters_a_day"]) == (8, 8)

    states = await letters.states(
        own_words="Ferries got me to school. Call me at +358 40 123 4567.", short=True
    )

    first, last = states[0], states[-1]
    assert (first["status"], first["body"], first["steps"]) == ("writing", "", [])
    counts = [len(state["steps"]) for state in states]
    assert counts == sorted(counts)
    assert (last["status"], last["body"]) == ("draft", LETTER)
    assert (last["in_doubt"], last["could_be_plainer"], last["advice"]) == (0, 0, [])
    assert [step["title"] for step in last["steps"]] == [
        "Read the ad and your profile", "Chose what goes in", "Wrote a first draft",
        "Checked 4 sentences", "Read it the way the employer would",
    ]  # fmt: skip
    assert (last["made_by"], last["short"]) == ("qwen3.8-27b on Groq", True)
    assert [line["kind"] for line in last["lines"]] == [
        "greeting", "text", "text", "closing", "closing",
    ]  # fmt: skip
    # What stands behind a sentence comes with it.
    basis = sentence(last, FIRST)
    assert basis["profile"][0]["text"] == "Built pipelines in Python and Spark"
    # A phone number is nobody's business but their own, and neither is a name.
    said = json.loads(models.calls.last.request.content)["messages"][1]["content"]
    assert "Said about this job: Ferries got me to school." in said
    assert not any(own in said for own in ("4567", "8888", "Test Person"))

    after = await letters.texts()
    assert after["letter"] == last
    assert after["letters_left"] == 7
    application = await letters.done("GET", f"/applications/{letters.application}")
    assert application["started"] is True


async def test_settling_what_a_check_found(letters: Letters) -> None:
    letter = await letters.own(LETTER.replace(FIRST, f"{FIRST} {MADE_UP} {WORN_OUT}"))
    assert (letter["status"], letter["made_by"], letter["steps"]) == ("draft", None, [])
    assert (letter["in_doubt"], letter["could_be_plainer"]) == (1, 1)
    assert "nine" in " ".join(sentence(letter, MADE_UP)["doubts"])
    assert sentence(letter, WORN_OUT)["habits"][0].startswith("\u201cI'm thrilled\u201d: ")
    path = f"/texts/{letter['id']}"
    assert code(await letters.ask("POST", f"{path}/approve")) == (409, "in_doubt")

    letter = await letters.decide(letter, MADE_UP, "vouch")
    assert letter["in_doubt"] == 0 and sentence(letter, MADE_UP)["vouched"]
    # The reason stays, so they can think again.
    assert sentence(letter, MADE_UP)["doubts"]
    letter = await letters.decide(letter, WORN_OUT, "keep")
    assert letter["could_be_plainer"] == 0 and sentence(letter, WORN_OUT)["kept"]

    approved = await letters.done("POST", f"{path}/approve")
    assert approved["status"] == "approved" and approved["approved_at"]
    # Once more changes nothing, in the history either.
    assert (await letters.done("POST", f"{path}/approve"))["approved_at"] == approved["approved_at"]
    application = await letters.done("GET", f"/applications/{letters.application}")
    assert [event["kind"] for event in application["events"]] == ["letter", "stage"]

    letter = await letters.decide(letter, MADE_UP, "reopen")
    assert (letter["status"], letter["in_doubt"]) == ("draft", 1)
    letter = await letters.decide(letter, MADE_UP, "remove")
    assert letter["in_doubt"] == 0
    assert f"{FIRST} {WORN_OUT} {SECOND}" in letter["body"]
    gone = await letters.ask("POST", f"{path}/sentences", sentence=MADE_UP, decision="vouch")
    assert code(gone) == (409, "changed")


async def test_an_approved_letter_as_a_word_file(letters: Letters, app: FastAPI) -> None:
    letter = await letters.own(LETTER)
    path = f"/texts/{letter['id']}"
    assert code(await letters.ask("GET", f"{path}/word")) == (409, "not_approved")
    await letters.done("POST", f"{path}/approve")
    async with app.state.sessionmaker() as session:
        contact = {"phone": "+358 40 123 4567", "links": ["https://www.github.com/test/"]}
        await session.execute(update(Profile).values(email="test@example.com", **contact))
        await session.commit()

    answer = await letters.ask("GET", f"{path}/word")
    assert answer.status_code == 200
    name = "Test-Person-Cover-Letter-Acme.docx"
    assert answer.headers["content-disposition"].endswith(f"''{name}")
    file = extract(answer.content)
    assert file.kind == "docx"
    top, _, rest = file.text.partition("Acme ")
    assert top.splitlines() == [
        "Test Person",
        "Data engineer",
        "Helsinki, Finland | +358 40 123 4567 | test@example.com | github.com/test",
        "Application for Data Engineer",
    ]
    today, _, rest = rest.partition("\n")
    assert today.endswith(str(datetime.now(UTC).year))
    assert rest.startswith("Helsinki, Finland\nDear Acme team,\n")
    assert rest.endswith(f"{THIRD} {LAST}\nKind regards,\nTest Person")
    assert [link.url for link in file.links] == [
        "tel:+358401234567", "mailto:test@example.com", "https://www.github.com/test/",
    ]  # fmt: skip
    with zipfile.ZipFile(io.BytesIO(answer.content)) as parts:
        about = parts.read("docProps/core.xml").decode()
        assert "Test Person" in about and "python-docx" not in about
        assert 'w:val="en-GB"' in parts.read("word/styles.xml").decode()


async def test_an_edit_keeps_what_was_decided(letters: Letters) -> None:
    letter = await letters.own(LETTER.replace(FIRST, f"{FIRST} {MADE_UP}"))
    await letters.decide(letter, MADE_UP, "vouch")
    path = f"/texts/{letter['id']}"
    await letters.done("POST", f"{path}/approve")

    body = letter["body"].replace(SECOND, "Before that I wrote dbt models.\u00a0 ")
    letter = await letters.done("PUT", path, body=f"{body}\n\n\n")
    assert (letter["status"], letter["approved_at"]) == ("draft", None)
    assert letter["in_doubt"] == 0 and sentence(letter, MADE_UP)["vouched"]
    assert f"{MADE_UP} Before that I wrote dbt models.\n\n{THIRD}" in letter["body"]
    # Written differently, it's another claim.
    letter = await letters.done("PUT", path, body=body.replace("nine people", "ten people"))
    assert letter["in_doubt"] == 1
    assert code(await letters.ask("PUT", path, body="  ")) == (422, "invalid_input")


async def test_putting_a_typo_right(letters: Letters) -> None:
    wrong = "I led nine poeple there, and nine poeple liked it."
    letter = await letters.own(LETTER.replace(FIRST, f"{FIRST} {wrong}"))
    assert (letter["in_doubt"], letter["misspelt"]) == (1, 1)
    [typo, _] = sentence(letter, wrong)["typos"]
    assert typo == {
        "word": "poeple", "meant": ["people"], "what": "\u201cpoeple\u201d looks like a typo.",
    }  # fmt: skip
    await letters.decide(letter, wrong, "vouch")
    await letters.done("POST", f"/texts/{letter['id']}/approve")

    now = (await letters.correct(letter, wrong, "poeple", "people")).json()

    right = wrong.replace("poeple", "people")
    assert f"{FIRST} {right} {SECOND}" in now["body"]
    # It's as true as it was, and they get to see it once more before it goes out.
    assert (now["in_doubt"], now["misspelt"], sentence(now, right)["vouched"]) == (0, 0, True)
    assert now["status"] == "draft" and now["before"]["was_approved"]
    gone = await letters.correct(letter, wrong, "poeple", "people")
    assert code(gone) == (409, "changed")
    assert code(await letters.correct(letter, right, "poeple", "people")) == (409, "changed")


async def test_interests_and_references_are_for_the_person_only(
    letters: Letters, models: respx.Route
) -> None:
    """No model gets to read them. What someone writes about them is true all the same."""
    coach = "On Sundays I coach a football team of 14 girls."
    body = LETTER.replace(LAST, f"{LAST} {coach}")
    assert (await letters.own(body))["in_doubt"] == 1
    interests = {"heading": "Interests", "lines": ["Coaching a football team of 14 girls"]}
    referees = {"heading": "References", "lines": ["Anna Virtanen, anna.virtanen@kuura.example"]}
    await letters.done("PUT", "/profile/sections", sections=[interests, referees])
    assert (await letters.own(body))["in_doubt"] == 0

    models.mock(return_value=GOOD_DRAFT)
    assert (await letters.write())["status"] == "draft"
    sent = " ".join(call.request.content.decode() for call in models.calls)
    assert "Spark" in sent and "football" not in sent and "Virtanen" not in sent


async def test_a_word_that_only_looks_like_a_typo(letters: Letters) -> None:
    odd = "My team calls the report the seperate one."
    letter = await letters.own(LETTER.replace(FIRST, f"{FIRST} {odd}"))
    assert letter["misspelt"] == 1
    letter = await letters.decide(letter, odd, "keep")
    assert letter["misspelt"] == 0 and sentence(letter, odd)["typos"]


async def test_a_letter_in_german(letters: Letters) -> None:
    """The checks would take every noun for a name that's neither in the ad nor on the profile."""
    said = (
        "Liebes Tulva-Team,\n\nBei Kuura betreibe ich vierzig Pipelines, die jede Nacht die "
        "Berichte des Vertriebs füllen. Wenn eine Zahl falsch aussieht, hält der Lauf an.\n\n"
        "Viele Grüße,\nMira Lind"
    )
    letter = await letters.own(said)
    assert (letter["language"], letter["checked"]) == ("de", False)
    assert (letter["in_doubt"], letter["could_be_plainer"]) == (0, 0)
    assert not any("about this job" in advice for advice in letter["advice"])
    approved = await letters.done("POST", f"/texts/{letter['id']}/approve")
    assert approved["status"] == "approved"
    assert (await letters.own("Dear Tulva team,\n\nI run 40 pipelines."))["checked"] is True


async def test_an_approved_letter_that_changes(letters: Letters) -> None:
    assert await letters.standing() is None
    letter = await letters.own(LETTER)
    assert await letters.standing() == "draft"
    path = f"/texts/{letter['id']}"
    approved = await letters.done("POST", f"{path}/approve")
    assert await letters.standing() == "approved"

    changed = await letters.decide(letter, SECOND, "remove")
    assert changed["status"] == "draft" and changed["before"]["was_approved"]
    # The one they approved stays the version before, however much changes after that.
    await letters.done("PUT", path, body=changed["body"].replace(LAST, "Let me show you one."))
    assert await letters.standing() == "draft"
    back = await letters.done("POST", f"{path}/previous")
    assert (back["body"], back["approved_at"]) == (LETTER, approved["approved_at"])


async def test_a_new_draft_and_back_again(letters: Letters, models: respx.Route) -> None:
    models.mock(return_value=GOOD_DRAFT)
    letter = await letters.write(own_words="I grew up next to a ferry line.")
    await letters.done("POST", f"/texts/{letter['id']}/approve")

    other = draft([SECOND, FIRST], [LAST, THIRD])
    models.mock(return_value=other)
    states = await letters.states(short=True)
    # The old one stays until the new one is done.
    assert states[0]["body"] == LETTER and states[0]["status"] == "writing"
    new = states[-1]
    assert (new["id"], new["status"], new["own_words"]) == (letter["id"], "draft", None)
    assert f"{SECOND} {FIRST}" in new["body"]
    assert new["before"] == {
        "tone": "plain", "opens": "them", "made_by": "qwen3.8-27b on Groq", "was_approved": True,
    }  # fmt: skip

    path = f"/texts/{letter['id']}/previous"
    back = await letters.done("POST", path)
    assert (back["body"], back["status"]) == (LETTER, "approved")
    assert back["own_words"] == "I grew up next to a ferry line."
    assert (await letters.done("POST", path))["body"] == new["body"]


async def test_a_letter_in_another_tone(letters: Letters, models: respx.Route) -> None:
    models.mock(return_value=draft([FIRST, SECOND], ["I've used Airflow too.", LAST]))
    there = await letters.texts()
    assert (there["suits"]["tone"], there["usual_tone"], there["has_own_tone"]) == (
        "plain", "plain", False,
    )  # fmt: skip
    letter = await letters.write(tone="formal")
    assert (letter["tone"], letter["opens"]) == ("formal", "them")
    assert "I have used Airflow too." in letter["body"]
    assert letter["body"].endswith("Yours sincerely,\nTest Person")
    said = json.loads(models.calls.last.request.content)["messages"][0]["content"]
    assert "Every word is written out" in said

    # It stays the tone of this letter, whatever is done to it.
    short = await letters.decide(letter, "I have used Airflow too.", "remove")
    assert short["tone"] == "formal"
    # Their own way needs texts of theirs, and nobody has a tone called "loud".
    assert (await letters.write(tone="own"))["tone"] == "plain"
    path = f"/applications/{letters.application}/letter"
    assert (await letters.ask("POST", path, tone="loud")).status_code == 422
    # What they wrote themselves has none.
    assert (await letters.own(LETTER))["tone"] is None


OTHER = draft([SECOND, FIRST], [THIRD, LAST])


async def test_two_drafts_to_choose_from(letters: Letters, models: respx.Route) -> None:
    models.mock(side_effect=[GOOD_DRAFT, OTHER])
    states = await letters.states(short=True, two=True, own_words="Ferries got me to school.")
    now = states[-1]
    assert (now["status"], now["opens"], now["tone"]) == ("draft", "reason", "plain")
    assert f"{SECOND} {FIRST}" in now["body"] and now["own_words"] == "Ferries got me to school."
    assert (now["before"]["opens"], now["before"]["was_approved"]) == ("them", False)
    # Whoever watches sees that the first is there, and it stays in sight.
    assert now["steps"][0]["title"] == "The first of two is ready"
    assert now["steps"][0]["found"] == "It begins with what they do."
    second = [state for state in states if state["opens"] == "reason"]
    assert second[0]["body"] == LETTER and second[0]["status"] == "writing"
    assert (await letters.texts())["letters_left"] == 6

    path = f"/texts/{now['id']}/previous"
    first = await letters.done("GET", path)
    assert (first["body"], first["opens"], first["before"]) == (LETTER, "them", None)
    assert sentence(first, FIRST)["profile"]
    # Looking at it changes nothing.
    assert (await letters.now())["body"] == now["body"]


async def test_the_second_of_two_comes_to_nothing(
    letters: Letters, app: FastAPI, models: respx.Route
) -> None:
    models.mock(side_effect=[GOOD_DRAFT, *[BUSY] * 9])
    letter = await letters.write(two=True)
    assert (letter["body"], letter["status"], letter["opens"]) == (LETTER, "draft", "them")
    assert (letter["problem"], letter["before"]) == ("models_busy", None)
    assert (await letters.texts())["letters_left"] == 7

    # And when it was the last one for today, there's one.
    async with app.state.sessionmaker() as session:
        await session.execute(update(DailyUsage).values(used=7))
        await session.execute(delete(ModelCall))
        await session.commit()
    models.mock(side_effect=[OTHER, GOOD_DRAFT])
    letter = await letters.write(two=True)
    assert (letter["problem"], letter["before"]["opens"]) == (None, "them")
    assert f"{SECOND} {FIRST}" in letter["body"]
    assert (await letters.texts())["letters_left"] == 0


async def test_the_best_of_both(letters: Letters, models: respx.Route) -> None:
    # Nobody has time to say the last sentence better.
    models.mock(side_effect=[GOOD_DRAFT, draft([SECOND, FIRST], [LAST, WORN_OUT]), *[BUSY] * 6])
    letter = await letters.write(two=True, tone="warm")
    letter = await letters.decide(letter, WORN_OUT, "keep")
    path = f"/texts/{letter['id']}/mix"
    ours, theirs = f"{SECOND} {FIRST}", f"{FIRST} {SECOND}"
    ends = f"{LAST} {WORN_OUT}"

    mixed = await letters.done("POST", path, paragraphs=[theirs, ends])
    assert mixed["body"] == (
        f"Hello Acme team,\n\n{theirs}\n\n{ends}\n\nWarm regards,\nTest Person"
    )
    assert (mixed["opens"], mixed["tone"], mixed["status"]) == ("them", "warm", "draft")
    # What stands behind a sentence and what they've said about it come along.
    assert sentence(mixed, WORN_OUT)["kept"] and sentence(mixed, FIRST)["profile"]
    assert mixed["before"]["opens"] == "work"
    back = await letters.done("POST", f"/texts/{letter['id']}/previous")
    assert ours in back["body"]

    # All of one is that one, and all of the other is the other.
    assert (await letters.done("POST", path, paragraphs=[ours, ends]))["body"] == back["body"]
    other = await letters.done("POST", path, paragraphs=[theirs, ends])
    assert (other["body"], other["before"]["opens"]) == (mixed["body"], "work")
    assert sentence(other, WORN_OUT)["kept"]
    # Nothing that isn't in either of them.
    refused = await letters.ask("POST", path, paragraphs=[theirs, "I led nine people."])
    assert code(refused) == (409, "changed")
    assert (await letters.ask("POST", path, paragraphs=[])).status_code == 422


async def test_without_a_version_before(letters: Letters) -> None:
    letter = await letters.own(LETTER)
    assert letter["before"] is None
    path = f"/texts/{letter['id']}"
    assert code(await letters.ask("GET", f"{path}/previous")) == (409, "nothing_before")
    refused = await letters.ask("POST", f"{path}/mix", paragraphs=[FIRST])
    assert code(refused) == (409, "nothing_before")


async def test_no_model_has_time(letters: Letters, models: respx.Route) -> None:
    models.mock(return_value=BUSY)
    failed = await letters.write()
    assert (failed["status"], failed["problem"], failed["body"]) == ("failed", "models_busy", "")
    assert failed["retry_at"] is not None
    assert failed["steps"][-1]["title"] == "No first draft"
    # It doesn't count.
    assert (await letters.texts())["letters_left"] == 8
    assert await letters.standing() is None
    assert (await letters.ask("POST", f"/texts/{failed['id']}/previous")).status_code == 409

    # One that's there already is still there, and still approved.
    letter = await letters.own(LETTER)
    assert letter["problem"] is None
    second = await letters.own(LETTER.replace(LAST, "I could show you one of the pipelines."))
    await letters.done("POST", f"/texts/{letter['id']}/approve")
    again = await letters.write(own_words="Ferries got me to school.")
    assert (again["status"], again["problem"]) == ("approved", "models_busy")
    assert (again["body"], again["own_words"]) == (second["body"], None)
    # And so is the one before it.
    back = await letters.done("POST", f"/texts/{letter['id']}/previous")
    assert back["body"] == LETTER


async def test_a_better_writer_has_time_again(
    letters: Letters, app: FastAPI, models: respx.Route
) -> None:
    models.mock(return_value=GOOD_DRAFT)
    letter = await letters.write()
    assert letter["made_by"] == "qwen3.8-27b on Groq"
    assert (await letters.texts())["better_writer"] is False

    def cloudflare(has_time: str) -> None:
        def answer(request: httpx.Request) -> httpx.Response:
            return GOOD_DRAFT if json.loads(request.content)["model"] == has_time else BUSY

        respx.post(CLOUDFLARE).mock(side_effect=answer)

    async def later() -> None:
        async with app.state.sessionmaker() as session:
            await session.execute(update(ModelCall).values(retry_at=None))
            await session.commit()

    # Groq is busy, and the same model at Cloudflare is as good.
    models.mock(return_value=BUSY)
    cloudflare("@cf/qwen/qwen3.8-27b")
    letter = await letters.write()
    assert letter["made_by"] == "qwen3.8-27b on Cloudflare"
    await later()
    assert (await letters.texts())["better_writer"] is False

    # That one is busy too, and another stands in for it.
    cloudflare("@cf/openai/gpt-oss-120b")
    letter = await letters.write()
    assert letter["made_by"] == "gpt-oss-120b on Cloudflare"
    assert (await letters.texts())["better_writer"] is False
    await later()
    assert (await letters.texts())["better_writer"] is True

    # They're happy with it.
    await letters.done("POST", f"/texts/{letter['id']}/approve")
    assert (await letters.texts())["better_writer"] is False


async def test_a_letter_whose_server_went_away(
    letters: Letters, app: FastAPI, user_id: uuid.UUID, models: respx.Route
) -> None:
    letter = await letters.own(LETTER)
    async with app.state.sessionmaker() as session:
        application = await store.board.find(
            session, user_id, uuid.UUID(letters.application), to_change=True
        )
        await store.begin_letter(session, application)
    assert (await letters.now())["status"] == "writing"
    assert await letters.standing() == "writing"
    path = f"/texts/{letter['id']}"
    assert code(await letters.ask("PUT", path, body="Hello.")) == (409, "still_writing")
    begin = await letters.ask("POST", f"/applications/{letters.application}/letter", short=True)
    assert code(begin) == (409, "still_writing")

    async with app.state.sessionmaker() as session:
        long_ago = datetime.now(UTC) - store.QUIET - timedelta(seconds=1)
        await session.execute(update(ApplicationText).values(updated_at=long_ago))
        await session.commit()
    assert await letters.standing() == "draft"
    found = await letters.now()
    assert (found["status"], found["problem"], found["body"]) == ("draft", "broke_off", LETTER)
    models.mock(return_value=GOOD_DRAFT)
    assert (await letters.write())["problem"] is None


async def test_one_sentence_again(letters: Letters, models: respx.Route) -> None:
    letter = await letters.own(LETTER.replace(FIRST, f"{MADE_UP} {FIRST}"))
    path = f"/texts/{letter['id']}/sentences/again"

    # The first try is no better, and the second one is.
    better = "The pipelines there ran on Spark."
    models.mock(side_effect=[fix(1, "I led ten people there."), fix(1, better)])
    letter = await letters.done("POST", path, sentence=MADE_UP)
    assert f"\n\n{better} {FIRST}" in letter["body"]
    assert (letter["in_doubt"], letter["status"]) == (0, "draft")
    first, second = (
        json.loads(call.request.content)["messages"][1]["content"] for call in models.calls
    )
    assert "Your profile doesn't mention" in first.partition("SENTENCES TO FIX")[2]
    assert "This was tried already: I led ten people there." in second

    # What they say along with it counts, for this sentence.
    said = "At Some Company I built pipelines in Python and Spark, and later in Kafka."
    models.mock(side_effect=[fix(2, said)])
    letter = await letters.done("POST", path, sentence=FIRST, wish="Add that I used Kafka later on")
    assert sentence(letter, said)["vouched"] and letter["in_doubt"] == 0

    # They asked for it, so they get it, and the mark with it.
    models.mock(return_value=fix(2, WORN_OUT))
    letter = await letters.done("POST", path, sentence=said, wish="Say that I'm thrilled")
    assert sentence(letter, WORN_OUT)["habits"] and letter["could_be_plainer"] == 1


async def test_when_a_sentence_gets_no_better(
    letters: Letters, app: FastAPI, models: respx.Route
) -> None:
    letter = await letters.own(LETTER)
    path = f"/texts/{letter['id']}/sentences/again"
    models.mock(return_value=fix(1, MADE_UP))
    assert code(await letters.ask("POST", path, sentence=FIRST)) == (409, "nothing_better")
    models.mock(return_value=fix(1, ""))
    assert code(await letters.ask("POST", path, sentence=FIRST)) == (409, "nothing_better")
    assert code(await letters.ask("POST", path, sentence="Not there.")) == (409, "changed")
    models.mock(return_value=BUSY)
    assert code(await letters.ask("POST", path, sentence=FIRST)) == (503, "models_busy")
    assert (await letters.now())["body"] == LETTER
    # Those without a model behind them don't count.
    async with app.state.sessionmaker() as session:
        [used] = await session.scalars(select(DailyUsage.used))
    assert used == 2


async def test_a_letter_needs_something_to_write_about(
    letters: Letters, app: FastAPI, models: respx.Route
) -> None:
    async with app.state.sessionmaker() as session:
        for item in await session.scalars(select(ProfileItem)):
            await session.delete(item)
        await session.commit()
    assert (await letters.texts())["can_write"] is False
    path = f"/applications/{letters.application}/letter"
    assert code(await letters.ask("POST", path, short=True)) == (409, "empty_profile")
    assert not models.called


async def test_only_so_many_letters_a_day(
    letters: Letters, app: FastAPI, user_id: uuid.UUID
) -> None:
    today = datetime.now(UTC).date()
    async with app.state.sessionmaker() as session:
        for action, used in (("write_letter", 8), ("write_sentence", 40)):
            session.add(DailyUsage(user_id=user_id, action=action, day=today, used=used))
        await session.commit()
    path = f"/applications/{letters.application}/letter"
    refused = await letters.ask("POST", path, short=True)
    assert code(refused) == (429, "daily_limit")
    assert "today's 8 letters" in refused.json()["error"]["message"]
    assert (await letters.texts())["letter"] is None
    letter = await letters.own(LETTER)
    again = await letters.ask("POST", f"/texts/{letter['id']}/sentences/again", sentence=FIRST)
    assert code(again) == (429, "daily_limit")


async def test_two_clicks_write_one_letter(letters: Letters, models: respx.Route) -> None:
    models.mock(return_value=GOOD_DRAFT)
    path = f"/applications/{letters.application}/letter"
    answers = await asyncio.gather(*(letters.ask("POST", path, short=True) for _ in range(2)))
    assert sorted(answer.status_code for answer in answers) == [200, 409]


async def test_deleting_a_letter(letters: Letters) -> None:
    letter = await letters.own(LETTER)
    assert (await letters.ask("DELETE", f"/texts/{letter['id']}")).status_code == 204
    assert (await letters.texts())["letter"] is None
    application = await letters.done("GET", f"/applications/{letters.application}")
    assert application["started"] is False


async def test_other_peoples_letters(
    letters: Letters, client: httpx.AsyncClient, make_token: TokenFactory
) -> None:
    letter = await letters.own(LETTER)
    stranger = Letters(client, auth(make_token(user_id=uuid.uuid4())))
    for method, path, body in (
        ("GET", f"/applications/{letters.application}/texts", {}),
        ("POST", f"/applications/{letters.application}/letter", {"short": True}),
        ("PUT", f"/applications/{letters.application}/letter", {"body": "Mine."}),
        ("PUT", f"/texts/{letter['id']}", {"body": "Mine."}),
        ("DELETE", f"/texts/{letter['id']}", {}),
        ("POST", f"/texts/{letter['id']}/approve", {}),
        ("POST", f"/texts/{letter['id']}/previous", {}),
        ("POST", f"/texts/{letter['id']}/sentences", {"sentence": FIRST, "decision": "remove"}),
        ("POST", f"/texts/{letter['id']}/sentences/again", {"sentence": FIRST}),
    ):
        assert code(await stranger.ask(method, path, **body)) == (404, "not_found"), path
    assert (await letters.now())["body"] == LETTER


# The check with real models, on a made-up person


async def test_checking_a_letter(
    client: httpx.AsyncClient, app: FastAPI, ids: dict[Opening, int], models: respx.Route
) -> None:
    async with app.state.sessionmaker() as session:
        await session.execute(update(Job).values(language="en"))
        await session.commit()
        secret = await session.scalar(
            select(InternalSetting.value).where(InternalSetting.key == "tick_secret")
        )
    headers = {"X-Tick-Secret": secret or ""}
    built = "At Saunavuoro I built a booking service in Python and FastAPI."
    claim = "I led nine people there."
    long_enough = "Some of it was new to me, and I liked that. " * 12
    models.mock(side_effect=[draft([built, claim], [long_enough]), fix(2, claim), fix(2, claim)])
    assert (await client.post("/internal/check-letter", json={})).status_code == 403
    response = await client.post("/internal/check-letter", json={}, headers=headers)

    found = response.json()
    assert (response.status_code, found["job"]) == (200, "Data Engineer, Acme")
    assert found["body"].startswith(f"Dear Acme team,\n\n{built} {claim}")
    assert [each["text"] for each in found["left"]] == [claim]
    assert found["steps"][-1]["title"] == "Tried again" and found["tokens"] > 0
    ask = "What makes a day at work a good one?"
    models.mock(side_effect=[model_reply(f"ASK: {ask}")])
    body = {"question": "What do you like about work?", "max_chars": 300}
    response = await client.post("/internal/check-letter", json=body, headers=headers)
    assert (response.json()["body"], response.json()["asks"]) == ("", ask)
    nobody = await client.post("/internal/check-letter", json={"job_id": 0}, headers=headers)
    assert nobody.status_code == 404
    # In another tone, and in the way that somebody writes.
    models.mock(return_value=draft([built], [long_enough]))
    for body, ends in (
        ({"tone": "formal", "opens": "work"}, "Yours sincerely"),
        ({"tone": "own", "samples": [CHATTY]}, "Best wishes"),
    ):
        response = await client.post("/internal/check-letter", json=body, headers=headers)
        assert f"\n\n{ends}," in response.json()["body"]
    # The made-up person is gone.
    async with app.state.sessionmaker() as session:
        assert await session.scalar(select(func.count()).select_from(Profile)) == 1
