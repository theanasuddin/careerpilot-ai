"""Letters and CV changes that the agent has made, with the models that write them."""

import asyncio
import json
import uuid
from collections.abc import Iterator
from typing import Any

import httpx
import pytest
import respx
from agents.testing import ScriptedModel
from fastapi import FastAPI
from sqlalchemy import func, select, update

from landswell.agent import papers
from landswell.agent.answer import best_so_far, check_answer
from landswell.agent.deadline import Deadline
from landswell.agent.desk import Desk
from landswell.agent.run import pursue
from landswell.agent.steps import Step
from landswell.db.models import (
    Application,
    ApplicationCv,
    ApplicationText,
    Attachment,
    DailyUsage,
    Job,
    ProfileItem,
)
from tests.agent_helpers import FERRIES, PIPELINES, Opening, call, calls, desk_of, says, set_up
from tests.cv_helpers import CLOUDFLARE, GROQ, model_reply
from tests.letter_helpers import BUSY
from tests.tailor_helpers import tailored
from tests.test_letters_api import FIRST, GOOD_DRAFT, LAST, LETTER, MADE_UP, SECOND, THIRD, draft

pytestmark = [pytest.mark.db, pytest.mark.usefixtures("db")]

ASKS = ("Data pipelines in production", "Python", "Kafka", "Data quality")
JOB = Opening("Data Engineer", ASKS, "Helsinki, Finland", company="kuura")


@pytest.fixture(autouse=True)
def models() -> Iterator[respx.Route]:
    """What Groq answers. Cloudflare only reads what others wrote."""
    with respx.mock:
        respx.post(CLOUDFLARE).mock(return_value=BUSY)
        yield respx.post(GROQ)


@pytest.fixture
def user_id() -> uuid.UUID:
    return uuid.uuid4()


@pytest.fixture
async def ids(app: FastAPI, user_id: uuid.UUID) -> dict[Opening, int]:
    return await set_up(app, user_id, PIPELINES, FERRIES, JOB)


@pytest.fixture
async def desk(app: FastAPI, user_id: uuid.UUID, ids: dict[Opening, int]) -> Desk:
    return await desk_of(app, user_id)


async def one(app: FastAPI, table: Any) -> Any:
    async with app.state.sessionmaker() as session:
        [row] = await session.scalars(select(table))
        return row


async def test_a_letter_in_a_run(
    app: FastAPI, user_id: uuid.UUID, ids: dict[Opening, int], models: respx.Route
) -> None:
    seen: list[tuple[str, str | None, str]] = []
    writing = asyncio.Event()

    async def listener(step: Step) -> None:
        seen.append((step.title, step.found, step.status))
        if step.found and step.found.endswith("Writing a first draft"):
            writing.set()

    async def answer(_: httpx.Request) -> httpx.Response:
        # They can read what it's doing before the model is done with it.
        await asyncio.wait_for(writing.wait(), 10)
        return GOOD_DRAFT

    desk = await desk_of(app, user_id, listener)
    desk.they_wrote = ["Write a letter to Acme. The ferries got me to school!"]
    models.mock(side_effect=answer)
    words = "The ferries got me to school! I love boats."
    said = await call(desk, "draft_cover_letter", id=ids[PIPELINES], their_words=words, short=True)

    letter = await one(app, ApplicationText)
    assert (letter.status, letter.body, letter.short) == ("draft", LETTER, True)
    # Only what they really wrote goes into it.
    assert letter.own_words == "The ferries got me to school!"
    application = await one(app, Application)
    assert (application.job_id, application.stage) == (ids[PIPELINES], "saved")

    paragraphs = f"{FIRST} {SECOND}\n{THIRD} {LAST}"
    assert said.startswith("The draft is on the application's page.\nIt has ")
    assert said.endswith(f" words:\n{paragraphs}")
    assert said in desk.told

    title = "Drafting a letter for Data Engineer at Acme"
    assert seen[0] == (title, None, "working")
    name, found, status = seen[-1]
    assert (name, status) == ("Drafted a letter for Data Engineer at Acme", "done")
    parts = (found or "").splitlines()
    assert parts[0].startswith("Read the ad and your profile: 7 lines of the ad and ")
    assert parts[1].startswith("Chose what goes in: it opens with your work at ")
    assert parts[2:] == [
        "Wrote a first draft: 60 words", "Checked 4 sentences: all of them hold up.",
    ]  # fmt: skip
    assert (title, f"{parts[0]}\n{parts[1]}\nWriting a first draft", "working") in seen
    assert desk.steps.all[-1].jobs == [ids[PIPELINES]]


async def test_what_else_the_ad_wants(
    app: FastAPI, desk: Desk, user_id: uuid.UUID, ids: dict[Opening, int], models: respx.Route
) -> None:
    ad = (
        "Send us your CV, a transcript of records and a work sample. "
        "If you like, you can add references."
    )
    async with app.state.sessionmaker() as session:
        await session.execute(update(Job).values(description_text=ad))
        session.add(
            Attachment(
                user_id=user_id, kind="work_sample", title="Ferry map", file_name="map.pdf",
                size_bytes=9, pages=1, sha256="1", storage_path="1",
            )
        )  # fmt: skip
        await session.commit()
    models.mock(return_value=GOOD_DRAFT)
    said = await call(desk, "draft_cover_letter", id=ids[PIPELINES])
    assert said.splitlines()[-4:] == [
        "The ad also asks for a work sample, and they have it here.",
        "The ad also asks for a transcript of records, and there's none in their documents. My "
        "Studyinfo (opintopolku.fi) gives you a link to your studies in Finland that anyone can "
        "open, and your university's own system has them as a PDF.",
        "The ad would also take a reference, and there's none in their documents. Ask someone "
        "you've worked with. On your profile, their name and number can go under a heading of "
        "their own.",
        "Work sample, Ferry map goes along so far. They choose that under What to send on the "
        "application's page.",
    ]


async def test_a_letter_in_the_tone_they_ask_for(
    app: FastAPI, desk: Desk, ids: dict[Opening, int], models: respx.Route
) -> None:
    models.mock(return_value=GOOD_DRAFT)
    said = await call(desk, "draft_cover_letter", id=ids[PIPELINES], tone="formal")
    letter = await one(app, ApplicationText)
    assert letter.tone == "formal" and letter.body.endswith("Yours sincerely,\nTest Person")
    assert said.startswith("The draft is on the application's page.")
    # A tone that doesn't exist is no reason to give up.
    await call(desk, "draft_cover_letter", id=ids[PIPELINES], tone="friendly", again=True)
    assert (await one(app, ApplicationText)).tone == "plain"


async def test_a_letter_that_is_there_already(
    app: FastAPI, desk: Desk, ids: dict[Opening, int], models: respx.Route
) -> None:
    models.mock(return_value=GOOD_DRAFT)
    await call(desk, "draft_cover_letter", id=ids[PIPELINES], short=True)
    asked = models.call_count
    said = await call(desk, "draft_cover_letter", id=ids[PIPELINES])
    assert models.call_count == asked
    assert said.startswith("They have a letter for this job already.") and FIRST in said
    step = desk.steps.all[-1]
    assert (step.title, step.found) == (
        "Read your letter for Data Engineer at Acme", "It's still a draft.",
    )  # fmt: skip

    async with app.state.sessionmaker() as session:
        await session.execute(
            update(ApplicationText).values(status="approved", approved_at=func.now())
        )
        await session.commit()
    await call(desk, "draft_cover_letter", id=ids[PIPELINES])
    assert desk.steps.all[-1].found == "You've approved it."

    await call(desk, "draft_cover_letter", id=ids[PIPELINES], short=True, again=True)
    assert models.call_count > asked
    assert (await one(app, ApplicationText)).status == "draft"


async def test_a_letter_with_something_in_doubt(
    app: FastAPI, desk: Desk, ids: dict[Opening, int], models: respx.Route
) -> None:
    async with app.state.sessionmaker() as session:
        await session.execute(update(Job).values(language="fi"))
        await session.commit()
    models.mock(return_value=draft([FIRST, MADE_UP], [THIRD, LAST]))
    said = await call(desk, "draft_cover_letter", id=ids[PIPELINES], short=True)
    assert f"Nothing backs these up, so they have to decide: \u201c{MADE_UP}\u201d" in said
    assert said.endswith("The ad is in Finnish, and the letter in English.")


async def test_words_they_never_wrote(
    app: FastAPI, desk: Desk, ids: dict[Opening, int], models: respx.Route
) -> None:
    models.mock(return_value=GOOD_DRAFT)
    desk.they_wrote = ["Write a letter to Acme"]
    said = await call(
        desk, "draft_cover_letter", id=ids[PIPELINES], short=True, their_words="I led nine people."
    )
    assert (await one(app, ApplicationText)).own_words is None
    assert said.endswith("their_words weren't theirs, so they aren't in it.")


async def test_no_model_has_time_for_a_letter(
    app: FastAPI, desk: Desk, ids: dict[Opening, int], models: respx.Route
) -> None:
    models.mock(return_value=BUSY)
    said = await call(desk, "draft_cover_letter", id=ids[PIPELINES], short=True)
    step = desk.steps.all[-1]
    assert (step.status, step.title) == ("failed", "Drafting a letter for Data Engineer at Acme")
    assert step.found and "busy" in step.found
    assert said == f"Nothing was written. This is what they see: {step.found}"
    # A letter that wasn't written can't be talked about as if it had been.
    answer = await check_answer(desk, "I drafted a letter for you. Try again later.", "A letter")
    assert answer.text == "Try again later."


async def test_only_so_many_letters(
    app: FastAPI, desk: Desk, user_id: uuid.UUID, ids: dict[Opening, int], models: respx.Route
) -> None:
    async with app.state.sessionmaker() as session:
        today = await session.scalar(select(func.current_date()))
        session.add(DailyUsage(user_id=user_id, action="write_letter", day=today, used=8))
        await session.commit()
    said = await call(desk, "draft_cover_letter", id=ids[PIPELINES])
    assert "You've had today's share of these. There are new ones tomorrow." in said
    assert (models.call_count, desk.steps.all[-1].status) == (0, "failed")


async def test_a_letter_about_nothing(
    app: FastAPI, desk: Desk, ids: dict[Opening, int], models: respx.Route
) -> None:
    async with app.state.sessionmaker() as session:
        for row in await session.scalars(select(ProfileItem)):
            await session.delete(row)
        await session.commit()
    said = await call(desk, "draft_cover_letter", id=ids[PIPELINES])
    assert "Your profile has no work or projects to write about yet." in said
    assert models.call_count == 0


async def test_no_time_left_for_it(
    desk: Desk, ids: dict[Opening, int], models: respx.Route
) -> None:
    desk.deadline = Deadline(20.0, 90.0)
    assert await call(desk, "draft_cover_letter", id=ids[PIPELINES]) == papers.NO_TIME
    assert await call(desk, "suggest_cv_changes", id=ids[PIPELINES]) == papers.NO_TIME
    assert (models.call_count, desk.steps.all) == (0, [])


async def test_a_job_that_nobody_knows(desk: Desk, ids: dict[Opening, int]) -> None:
    for tool in ("draft_cover_letter", "suggest_cv_changes"):
        assert await call(desk, tool, id=max(ids.values()) + 40) == papers.NO_SUCH_JOB


LINE = "Built pipelines in Python and Spark"
BETTER = "Built data pipelines in Python and Spark"
HEADLINE = "Data engineer, Python and Spark"
SUMMARY = "I have built data pipelines in Python and Spark at Some Company since 2023."


async def test_cv_changes_in_a_run(
    app: FastAPI, desk: Desk, ids: dict[Opening, int], models: respx.Route
) -> None:
    models.mock(return_value=tailored(HEADLINE, [SUMMARY], {7: BETTER}))
    said = await call(desk, "suggest_cv_changes", id=ids[JOB])

    row = await one(app, ApplicationCv)
    changes = len(row.changes)
    assert changes >= 3 and row.status == "ready"
    many = f"{changes} suggestions: {changes} to go through"
    assert said.startswith(f"They're on the application's CV page.\n{many}\n- ")
    assert f"- a headline: {HEADLINE}" in said and f"- a line in other words: {BETTER}" in said
    step = desk.steps.all[-1]
    assert (step.title, step.status) == ("Went through your CV for Data Engineer at Kuura", "done")
    assert step.found and step.found.endswith(many) and "\n" in step.found

    asked = models.call_count
    said = await call(desk, "suggest_cv_changes", id=ids[JOB])
    assert models.call_count == asked
    assert said.startswith("They have suggestions for this job already.") and BETTER in said
    assert desk.steps.all[-1].title == "Read your CV for Data Engineer at Kuura"


async def test_a_whole_run_with_a_letter(
    app: FastAPI, desk: Desk, ids: dict[Opening, int], models: respx.Route
) -> None:
    """The small model says that they want a letter. The agent forgets, and is sent back."""

    def answer(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        if "wants" in json.dumps(body.get("response_format")):
            return model_reply({"about_work": True, "wants": ["letter"]})
        return GOOD_DRAFT

    models.mock(side_effect=answer)
    model = ScriptedModel(
        [
            calls("read_jobs", "c1", ids=[ids[PIPELINES]]),
            says("Dear Acme team, I would like to apply."),
            calls("draft_cover_letter", "c2", id=ids[PIPELINES], short=True),
            says(
                f"I drafted a letter for #{ids[PIPELINES]}, and it builds on your work at Some "
                "Company. Check it before you send it."
            ),
        ]
    )
    outcome = await pursue(desk, "Write a letter to Acme", model=model)
    model.assert_complete()
    sent_back = str(model.calls[2].input[-1])
    assert "First call draft_cover_letter, and don't write a letter yourself, because" in sent_back
    assert outcome.answer is not None
    assert outcome.answer.text == (
        "I drafted a letter for Data Engineer at Acme, and it builds on your work at Some "
        "Company. Check it before you send it."
    )


async def test_a_run_that_ends_after_the_letter(
    app: FastAPI, desk: Desk, ids: dict[Opening, int], models: respx.Route
) -> None:
    models.mock(return_value=GOOD_DRAFT)
    await call(desk, "read_jobs", ids=[ids[PIPELINES]])
    await call(desk, "draft_cover_letter", id=ids[PIPELINES], short=True)
    answer = await best_so_far(desk, "The free models are all busy.")
    assert (answer.text, answer.jobs) == (
        "The free models are all busy. Before that it drafted a letter for Data Engineer at Acme.",
        (),
    )
