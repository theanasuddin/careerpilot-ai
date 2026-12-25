"""What a letter is going to say: reading a plan, and writing from it."""

import json
from collections.abc import AsyncIterator, Iterator

import pytest
import respx
from fastapi import FastAPI
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from careerpilot.core.config import Settings
from careerpilot.db.models import ModelCall
from careerpilot.letters.plan import EXAMPLES, PARTS, read_plan
from careerpilot.letters.write import Writer
from careerpilot.llm.router import ROUTES
from tests.cv_helpers import CLOUDFLARE, GROQ, model_reply
from tests.letter_helpers import BUSY, draft, grounds

FIRST = (
    "At Kuura I run forty Airflow pipelines every night, and they fill the reports that the sales "
    "team reads in the morning. When a number looks wrong, a check I wrote in Python stops the "
    "pipeline."
)
SECOND = (
    "Before that I built REST APIs in Kotlin at Loimu, and an index made one search quicker. I "
    "haven't used Kafka at work, but I'd like to learn it on your payment events."
)
LAST = (
    "I could show you the check and its tests, and talk through how the reports moved from Excel "
    "to Power BI without anyone missing a morning."
)
PLAN = """\
OPEN: You run card payments that have to add up.
CLOSEST: The forty Airflow pipelines at Kuura.
SHARED: My numbers have to add up before the morning, too.
MORE: REST APIs in Kotlin at Loimu.
START: The late payments, because my checks at Kuura look for the same thing.
SHOW: The check and its tests."""


@pytest.mark.parametrize("example", EXAMPLES)
def test_the_examples_are_plans(example: str) -> None:
    plan = read_plan(example)
    assert tuple(plan.parts) == PARTS
    assert str(plan) == example


def test_models_dress_up_a_plan() -> None:
    plan = read_plan(
        "Here is the plan:\n\n**OPEN:** You run card payments\u2014fast.\n\n- **CLOSEST**: The "
        "pipelines.\nThey run at night.\n3. SHARED - Numbers have to add up.\nSHOW:\nMORE: APIs."
    )
    assert plan.parts == {
        "OPEN": "You run card payments, fast.",
        "CLOSEST": "The pipelines. They run at night.",
        "SHARED": "Numbers have to add up.",
        "MORE": "APIs.",
    }
    assert plan.in_common == "Numbers have to add up."


@pytest.mark.parametrize(
    "text",
    ["", "Dear Tulva team, I run forty pipelines.", "OPEN: You run payments.\nSHOW: The check."],
)
def test_what_isnt_a_plan(text: str) -> None:
    with pytest.raises(ValueError, match="no plan"):
        read_plan(text)


# Writing from one


@pytest.fixture
def providers() -> Iterator[None]:
    with respx.mock:
        yield


@pytest.fixture
async def session(db: None, app: FastAPI, providers: None) -> AsyncIterator[AsyncSession]:
    async with app.state.sessionmaker() as session:
        yield session


@pytest.mark.db
async def test_one_model_plans_and_another_writes(
    session: AsyncSession, settings: Settings
) -> None:
    groq = respx.post(GROQ).mock(side_effect=[model_reply(PLAN), draft([FIRST], [SECOND], [LAST])])

    writer = Writer(session, settings, grounds(), planners=ROUTES["plan_text"])
    written = await writer.letter("Mira Lind")

    assert FIRST in written.body
    assert [step.kind for step in written.steps] == ["read", "plan", "draft", "check"]
    plan = written.steps[1]
    assert (plan.title, plan.status) == ("Planned the letter", "done")
    assert plan.found == (
        "What you have in common: \u201cMy numbers have to add up before the morning, too.\u201d"
    )
    planner, asked = (json.loads(call.request.content) for call in groq.calls)
    assert (planner["model"], asked["model"]) == ("openai/gpt-oss-120b", "qwen/qwen3.8-27b")
    assert planner["reasoning_effort"] == "medium"
    # Both get the same lines, and the writer gets the plan after them.
    lines = planner["messages"][-1]["content"]
    assert asked["messages"][-1]["content"] == f"{lines}\n\nTHE PLAN\n{PLAN}"
    calls = await session.scalars(select(ModelCall.purpose).order_by(ModelCall.id))
    assert list(calls) == ["plan_text", "write_text"]


@pytest.mark.db
async def test_who_gives_no_plan_makes_way_for_the_next(
    session: AsyncSession, settings: Settings
) -> None:
    respx.post(GROQ).mock(
        side_effect=[model_reply("Dear Tulva team,"), draft([FIRST], [SECOND], [LAST])]
    )
    respx.post(CLOUDFLARE).mock(return_value=model_reply(PLAN))

    writer = Writer(session, settings, grounds(), planners=ROUTES["plan_text"])
    written = await writer.letter("Mira Lind")

    assert written.steps[1].made_by == "gpt-oss-120b on Cloudflare"
    assert written.made_by == "qwen3.8-27b on Groq"


@pytest.mark.db
async def test_a_letter_gets_written_without_a_plan_too(
    session: AsyncSession, settings: Settings
) -> None:
    groq = respx.post(GROQ).mock(side_effect=[BUSY, draft([FIRST], [SECOND], [LAST])])

    writer = Writer(session, settings, grounds(), planners=ROUTES["plan_text"][:1])
    written = await writer.letter("Mira Lind")

    assert FIRST in written.body
    assert (written.steps[1].kind, written.steps[1].status) == ("plan", "failed")
    assert "THE PLAN" not in json.loads(groq.calls[-1].request.content)["messages"][-1]["content"]
