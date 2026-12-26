"""Questions from application forms in the API: a draft, or the person's own word."""

import json
import uuid
from collections.abc import Iterator
from datetime import UTC, datetime
from typing import Any

import httpx
import pytest
import respx
from fastapi import FastAPI
from sqlalchemy import delete

from landswell.db.models import DailyUsage, ProfileItem
from landswell.letters.store import MAX_QUESTIONS
from tests.agent_helpers import PIPELINES, SAUNAS, Opening, set_up
from tests.conftest import TokenFactory, auth
from tests.cv_helpers import CLOUDFLARE, GROQ, model_reply
from tests.letter_helpers import BUSY, Letters, code, fix, sentence

pytestmark = [pytest.mark.db, pytest.mark.usefixtures("db")]

PROUD = "Tell us about a project you're proud of."
SALARY = "What are your salary expectations?"
FIRST = "The pipelines I built in Python and Spark at Some Company."
SECOND = "They were the first ones that I could show to someone else and have them make sense."
MADE_UP = "I led nine people there."
ASK = "What was the last thing you disagreed about at work?"


@pytest.fixture(autouse=True)
def models() -> Iterator[respx.Route]:
    """What Groq answers. Cloudflare has nothing to say."""
    with respx.mock:
        respx.post(CLOUDFLARE).mock(return_value=BUSY)
        yield respx.post(GROQ)


@pytest.fixture
def user_id() -> uuid.UUID:
    return uuid.uuid4()


@pytest.fixture
async def ids(app: FastAPI, user_id: uuid.UUID) -> dict[Opening, int]:
    return await set_up(app, user_id, PIPELINES, SAUNAS)


@pytest.fixture
async def form(
    client: httpx.AsyncClient, make_token: TokenFactory, user_id: uuid.UUID, ids: dict[Opening, int]
) -> Letters:
    form = Letters(client, auth(make_token(user_id=user_id)))
    form.application = (await form.done("PUT", f"/jobs/{ids[PIPELINES]}/saved"))["id"]
    return form


def answer(*sentences: str, ask: str = "") -> httpx.Response:
    return model_reply(f"ASK: {ask}" if ask else " ".join(sentences))


async def add(form: Letters, question: str, **more: Any) -> Any:
    path = f"/applications/{form.application}/answers"
    return await form.done("POST", path, question=question, **more)


async def write(form: Letters, text: Any, own_words: str | None = None) -> Any:
    return (await form.states(f"/texts/{text['id']}/draft", own_words=own_words))[-1]


async def answers(form: Letters) -> list[Any]:
    return (await form.texts())["answers"]


async def test_a_question_and_its_answer(form: Letters, models: respx.Route) -> None:
    before = await form.texts()
    assert (before["answers"], before["answers_left"], before["answers_a_day"]) == ([], 12, 12)
    text = await add(form, f"  {PROUD} ", max_chars=300)
    assert (text["kind"], text["question"], text["max_chars"]) == ("answer", PROUD, 300)
    assert (text["status"], text["body"], text["only_you"], text["asks"]) == (
        "draft",
        "",
        None,
        None,
    )

    models.mock(return_value=answer(FIRST, MADE_UP, SECOND))
    models.side_effect = [answer(FIRST, MADE_UP, SECOND), fix(2, "I liked building them.")]
    states = await form.states(f"/texts/{text['id']}/draft", own_words="Pick the pipelines.")

    assert states[0]["status"] == "writing" and states[0]["body"] == ""
    done = states[-1]
    body = f"{FIRST} I liked building them. {SECOND}"
    assert (done["status"], done["body"], done["chars"]) == ("draft", body, len(body))
    assert (done["in_doubt"], done["own_words"]) == (0, "Pick the pipelines.")
    assert sentence(done, FIRST)["profile"][0]["text"] == "Built pipelines in Python and Spark"
    said = json.loads(models.calls[0].request.content)["messages"]
    assert "has 40 words at most" in said[0]["content"]
    assert said[1]["content"].startswith(f"QUESTION\n{PROUD}\n\nAD\n1. ")
    assert "Said about this job: Pick the pipelines." in said[1]["content"]

    now = await form.texts()
    assert now["answers"] == [done]
    assert (now["answers_left"], now["letters_left"], now["letter"]) == (11, 8, None)
    approved = await form.done("POST", f"/texts/{text['id']}/approve")
    assert approved["status"] == "approved"
    application = await form.done("GET", f"/applications/{form.application}")
    assert application["events"][0]["kind"] == "answer"
    assert application["events"][0]["text"] == PROUD
    # It isn't a letter, on the board or as a file.
    assert await form.standing() is None
    assert (await form.ask("GET", f"/texts/{text['id']}/word")).status_code == 404


async def test_how_many_there_are(form: Letters, models: respx.Route) -> None:
    async def there() -> int:
        [application] = (await form.done("GET", "/applications"))["items"]
        return application["answers"]

    models.mock(return_value=answer(FIRST, SECOND))
    proud = await add(form, PROUD)
    assert await there() == 0
    await write(form, proud)
    await add(form, SALARY)
    # The one about the pay is still a question.
    assert await there() == 1


async def test_what_only_the_person_knows(form: Letters) -> None:
    text = await add(form, SALARY)
    assert text["only_you"] == "Only you know what you'd like to earn."

    text = await form.done("PUT", f"/texts/{text['id']}", body="About 4,800 euros a month.")

    # There's nothing to hold it to, and nothing left to approve.
    assert (text["in_doubt"], text["could_be_plainer"]) == (0, 0)
    assert text["status"] == "approved" and text["approved_at"]
    text = await form.done("PUT", f"/texts/{text['id']}", body="5,000 euros a month.")
    assert (text["status"], text["body"]) == ("approved", "5,000 euros a month.")
    # Within a few minutes, that's one thing they did.
    application = await form.done("GET", f"/applications/{form.application}")
    assert [event["kind"] for event in application["events"]] == ["answer", "stage"]

    # A typo shows all the same, and there's still nothing to approve once it's gone.
    body = "I'd like to recieve 5,000 euros a month."
    text = await form.done("PUT", f"/texts/{text['id']}", body=body)
    assert (text["misspelt"], text["status"]) == (1, "approved")
    text = (await form.correct(text, body, "recieve", "receive")).json()
    assert (text["misspelt"], text["status"]) == (0, "approved")
    assert text["body"] == "I'd like to receive 5,000 euros a month."


async def test_an_answer_from_another_form(form: Letters, ids: dict[Opening, int]) -> None:
    for question, body in ((SALARY, "4,800 euros a month."), ("Why Acme?", "The pipelines.")):
        text = await add(form, question)
        await form.done("PUT", f"/texts/{text['id']}", body=body)
        await form.done("POST", f"/texts/{text['id']}/approve")
    draft = await add(form, PROUD)
    await form.done("PUT", f"/texts/{draft['id']}", body=FIRST)

    form.application = (await form.done("PUT", f"/jobs/{ids[SAUNAS]}/saved"))["id"]
    asked = await add(form, "What would you like to earn?")
    assert asked["earlier"]["question"] == SALARY
    assert asked["earlier"]["body"] == "4,800 euros a month."
    assert asked["earlier"]["company"] == "Acme"
    # What they told one employer about itself is no use to another, and a draft isn't an answer.
    assert (await add(form, "Why Borealis?"))["earlier"] is None
    assert (await add(form, PROUD))["earlier"] is None

    assert [bool(each["earlier"]) for each in await answers(form)] == [True, False, False]
    text = await form.done("PUT", f"/texts/{asked['id']}", body=asked["earlier"]["body"])
    assert text["earlier"] is None


async def test_the_same_question_twice(form: Letters) -> None:
    first = await add(form, PROUD, max_chars=300)
    again = await add(form, PROUD.upper(), max_chars=500)
    assert (again["id"], again["question"], again["max_chars"]) == (first["id"], PROUD, 500)
    assert len(await answers(form)) == 1


async def test_a_story_that_is_not_on_the_profile(form: Letters, models: respx.Route) -> None:
    text = await add(form, "Tell us about a time you disagreed with someone.")
    ask = "What was it about, what did you do, and how did it end?"
    assert (text["asks"], text["status"], text["steps"]) == (ask, "draft", [])
    # Nobody has to make one up, even when they press the button all the same.
    text = await write(form, text)
    assert (text["asks"], text["body"], models.call_count) == (ask, "", 0)

    models.mock(return_value=answer("We disagreed about dbt."))
    text = await write(form, text, own_words="We disagreed about dbt.")
    assert (text["asks"], text["body"]) == (None, "We disagreed about dbt.")


async def test_a_model_that_needs_to_know_more(form: Letters, models: respx.Route) -> None:
    text = await add(form, "What do you think of our app?")
    assert text["asks"] is None
    models.mock(return_value=answer(ask=ASK))
    text = await write(form, text)
    assert (text["status"], text["body"], text["asks"]) == ("draft", "", ASK)
    assert text["steps"][-1]["title"] == "Has a question for you"

    models.mock(return_value=answer("We disagreed about dbt, and I liked it."))
    text = await write(form, text, own_words="We disagreed about dbt.")
    assert text["asks"] is None and text["body"].startswith("We disagreed about dbt")

    # An answer that's there already stays when the next try has a question.
    models.mock(return_value=answer(ask=ASK))
    again = await write(form, text)
    assert (again["body"], again["asks"], again["status"]) == (text["body"], ASK, "draft")
    assert again["own_words"] == "We disagreed about dbt."
    approved = await form.done("POST", f"/texts/{text['id']}/approve")
    assert (approved["status"], approved["asks"]) == ("approved", None)


async def test_a_busy_day(form: Letters, models: respx.Route) -> None:
    models.mock(return_value=BUSY)
    text = await write(form, await add(form, PROUD))
    assert (text["status"], text["problem"], text["body"]) == ("failed", "models_busy", "")
    # It doesn't count.
    assert (await form.texts())["answers_left"] == 12
    text = await form.done("PUT", f"/texts/{text['id']}", body=FIRST)
    assert (text["status"], text["problem"]) == ("draft", None)


async def test_one_sentence_of_an_answer_again(form: Letters, models: respx.Route) -> None:
    text = await add(form, PROUD)
    text = await form.done("PUT", f"/texts/{text['id']}", body=f"{FIRST} {MADE_UP}")
    assert text["in_doubt"] == 1
    assert code(await form.ask("POST", f"/texts/{text['id']}/approve")) == (409, "in_doubt")

    models.mock(return_value=fix(2, "I liked building them."))
    path = f"/texts/{text['id']}/sentences/again"
    text = await form.done("POST", path, sentence=MADE_UP)

    assert text["body"] == f"{FIRST} I liked building them."
    question = json.loads(models.calls.last.request.content)["messages"][1]["content"]
    assert question.startswith(f"QUESTION\n{PROUD}\n")


async def test_only_so_many_answers(form: Letters, app: FastAPI, user_id: uuid.UUID) -> None:
    text = await add(form, PROUD)
    async with app.state.sessionmaker() as session:
        today = datetime.now(UTC).date()
        session.add(DailyUsage(user_id=user_id, action="write_answer", day=today, used=12))
        await session.commit()
    refused = await form.ask("POST", f"/texts/{text['id']}/draft", own_words=None)
    assert code(refused) == (429, "daily_limit")
    assert "today's 12 answers" in refused.json()["error"]["message"]
    assert (await answers(form))[0]["status"] == "draft"

    for number in range(MAX_QUESTIONS - 1):
        await add(form, f"Question number {number}?")
    path = f"/applications/{form.application}/answers"
    assert code(await form.ask("POST", path, question="One more?")) == (409, "too_many_questions")


async def test_an_answer_needs_something_to_write_about(
    form: Letters, app: FastAPI, user_id: uuid.UUID
) -> None:
    text = await add(form, PROUD)
    async with app.state.sessionmaker() as session:
        await session.execute(delete(ProfileItem))
        await session.commit()
    refused = await form.ask("POST", f"/texts/{text['id']}/draft", own_words=None)
    assert code(refused) == (409, "empty_profile")


async def test_other_peoples_questions(
    form: Letters, client: httpx.AsyncClient, make_token: TokenFactory
) -> None:
    text = await add(form, PROUD)
    stranger = Letters(client, auth(make_token(user_id=uuid.uuid4())))
    for method, path, body in (
        ("POST", f"/applications/{form.application}/answers", {"question": PROUD}),
        ("POST", f"/texts/{text['id']}/draft", {"own_words": None}),
        ("PUT", f"/texts/{text['id']}", {"body": "Mine."}),
        ("DELETE", f"/texts/{text['id']}", {}),
    ):
        assert (await stranger.ask(method, path, **body)).status_code == 404
    letter = await form.own(FIRST)
    # A letter has its own way to be written.
    path = f"/texts/{letter['id']}/draft"
    assert (await form.ask("POST", path, own_words=None)).status_code == 404

    assert (await form.ask("DELETE", f"/texts/{text['id']}")).status_code == 204
    assert await answers(form) == []
