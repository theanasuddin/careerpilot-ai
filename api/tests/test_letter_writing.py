"""Writing a letter: the draft, the checks, and what happens to sentences that fail one."""

import json
from collections.abc import AsyncIterator, Iterator, Sequence
from typing import Any

import httpx
import pytest
import respx
from fastapi import FastAPI
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from careerpilot.core.config import Settings
from careerpilot.db.models import ModelCall
from careerpilot.letters.write import Step, Writer
from careerpilot.llm.router import NoModelAvailable
from tests.cv_helpers import CLOUDFLARE, GROQ, model_reply
from tests.letter_helpers import PROFILE, grounds

pytestmark = pytest.mark.db

FIRST = (
    "At Kuura I run forty Airflow pipelines every night, and they fill the reports that the sales "
    "team reads in the morning."
)
SECOND = "When a number looks wrong, a check I wrote in Python stops the pipeline."
THIRD = "Before that I built REST APIs in Kotlin at Loimu, and an index made one search quicker."
KAFKA = "I haven't used Kafka at work, but I'd like to learn it on your payment events."
OFFER = (
    "I could show you the check and its tests, and talk through how the reports moved from Excel "
    "to Power BI without anyone missing a morning."
)
MADE_UP = "I led the data team there and ran everything on Kubernetes."
WORN_OUT = "I'm very excited about your company."
BUSY = httpx.Response(429, headers={"retry-after": "60"}, json={"error": {"message": "slow"}})


@pytest.fixture(autouse=True)
def providers() -> Iterator[None]:
    with respx.mock:
        yield


@pytest.fixture
async def session(db: None, app: FastAPI) -> AsyncIterator[AsyncSession]:
    async with app.state.sessionmaker() as session:
        yield session


def draft(*paragraphs: Sequence[str], profile: Sequence[int] = ()) -> httpx.Response:
    return model_reply(
        {
            "plan": "The pipelines answer the platform.",
            "paragraphs": [
                {"sentences": [{"ad": [], "profile": [*profile], "text": text} for text in each]}
                for each in paragraphs
            ],
        }
    )


def fixes(**texts: str) -> httpx.Response:
    """fixes(s3="...") is a new third sentence."""
    rows = [
        {"number": int(name[1:]), "ad": [], "profile": [], "text": text}
        for name, text in texts.items()
    ]
    return model_reply({"sentences": rows})


async def write(
    session: AsyncSession, settings: Settings, *, short: bool = False
) -> tuple[str, list[Step]]:
    written = await Writer(session, settings, grounds()).letter("Mira Lind", short=short)
    return written.body, written.steps


def asked(route: respx.Route) -> list[dict[str, Any]]:
    return [json.loads(call.request.content) for call in route.calls]


async def test_a_draft_without_problems_is_the_letter(
    session: AsyncSession, settings: Settings
) -> None:
    groq = respx.post(GROQ).mock(
        side_effect=[draft([FIRST, SECOND], [THIRD, KAFKA], [OFFER], profile=[3])]
    )
    told: list[list[str]] = []

    async def tell(steps: Sequence[Step]) -> None:
        told.append([step.title for step in steps])

    written = await Writer(session, settings, grounds(), tell=tell).letter("Mira Lind")

    assert written.body == (
        f"Dear Tulva team,\n\n{FIRST} {SECOND}\n\n{THIRD} {KAFKA}\n\n{OFFER}\n\n"
        "Kind regards,\nMira Lind"
    )
    assert written.made_by == "gpt-oss-120b on Groq"
    assert written.named[FIRST].profile == (PROFILE[2],)
    read = "Read the ad and your profile"
    assert told[-1] == [read, "Wrote a first draft", "Checked 5 sentences"]
    assert [read, "Writing a first draft"] in told
    assert [step.found for step in written.steps][1:] == ["95 words", "All of them hold up."]
    [question] = asked(groq)
    said = question["messages"][1]["content"]
    assert said.startswith("AD\n1. Senior Data Engineer at Tulva Payments Oy in Espoo, Finland\n")
    assert "\n\nPROFILE\n1. Lives in: Tampere, Finland\n" in said
    assert question["temperature"] == 0.6


async def test_only_the_sentences_with_a_problem_are_written_again(
    session: AsyncSession, settings: Settings
) -> None:
    groq = respx.post(GROQ).mock(
        side_effect=[
            draft([WORN_OUT, FIRST, SECOND], [MADE_UP, THIRD], [OFFER]),
            fixes(
                s1="Your payment events and my nightly pipelines have a lot in common.",
                s2="Someone asked for this one too.",
                s4="I also helped two new developers there.",
            ),
        ]
    )

    body, steps = await write(session, settings)

    assert "Your payment events and my nightly pipelines have a lot in common. At Kuura" in body
    assert WORN_OUT not in body and MADE_UP not in body
    # Nobody asked for a new second sentence.
    assert FIRST in body
    assert [(step.title, step.found) for step in steps[2:]] == [
        (
            "Checked 6 sentences",
            "1 says more than your profile or the ad, and 1 sounds like a machine.",
        ),
        ("Wrote 2 sentences again", None),
        ("Checked again", "All of them hold up."),
    ]
    [worn_out, made_up] = steps[3].changes
    assert worn_out["was"] == WORN_OUT
    assert worn_out["why"][0].startswith("\u201cI'm very excited\u201d: Say what interests you")
    assert "Your profile doesn't mention Kubernetes" in " ".join(made_up["why"])
    first, second = asked(groq)
    assert (first["model"], second["model"]) == ("openai/gpt-oss-120b", "qwen/qwen3.8-27b")
    to_fix = second["messages"][1]["content"].partition("SENTENCES TO FIX\n")[2]
    assert to_fix.startswith(f"1. {WORN_OUT}\n- ") and f"\n4. {MADE_UP}\n- " in to_fix
    assert FIRST not in to_fix


async def test_a_new_sentence_has_to_be_better(session: AsyncSession, settings: Settings) -> None:
    respx.post(GROQ).mock(
        side_effect=[
            draft([FIRST, SECOND, MADE_UP], [THIRD, OFFER]),
            fixes(s3="I managed the data team there and kept everything on Kubernetes."),
        ]
    )

    body, steps = await write(session, settings)

    assert MADE_UP in body
    assert (steps[-1].title, steps[-1].found) == ("Tried again", "Nothing better came of it.")


async def test_a_sentence_goes_when_nothing_true_is_left(
    session: AsyncSession, settings: Settings
) -> None:
    respx.post(GROQ).mock(
        side_effect=[
            draft([FIRST, SECOND], [MADE_UP], [THIRD, WORN_OUT, OFFER]),
            fixes(s3="", s5=""),
            fixes(s4="Your payment events are what I'd like to work on."),
        ]
    )

    body, steps = await write(session, settings)

    # Its paragraph goes with it. A worn-out phrase isn't a reason to leave something out.
    assert f"{SECOND}\n\n{THIRD}" in body
    assert "Your payment events are what I'd like to work on." in body
    assert [step.title for step in steps[2:]] == [
        "Checked 6 sentences", "Wrote 1 sentence again", "Checked again",
        "Wrote 1 sentence again", "Checked again",
    ]  # fmt: skip
    assert steps[3].changes[0]["now"] == ""


async def test_what_cannot_be_fixed_is_left_for_the_person(
    session: AsyncSession, settings: Settings
) -> None:
    respx.post(GROQ).mock(side_effect=[draft([FIRST, SECOND, MADE_UP], [THIRD, OFFER]), BUSY, BUSY])
    respx.post(CLOUDFLARE).mock(return_value=BUSY)

    body, steps = await write(session, settings)

    assert MADE_UP in body
    assert (steps[-1].status, steps[-1].title) == ("failed", "Couldn't write 1 sentence again")


async def test_without_a_model_there_is_no_letter(
    session: AsyncSession, settings: Settings
) -> None:
    respx.post(GROQ).mock(return_value=BUSY)
    respx.post(CLOUDFLARE).mock(return_value=BUSY)
    writer = Writer(session, settings, grounds())

    with pytest.raises(NoModelAvailable):
        await writer.letter("Mira Lind")

    assert [(step.title, step.status) for step in writer.steps] == [
        ("Read the ad and your profile", "done"),
        ("No first draft", "failed"),
    ]


async def test_half_a_letter_is_not_enough(session: AsyncSession, settings: Settings) -> None:
    respx.post(GROQ).mock(
        side_effect=[draft([SECOND]), draft([FIRST, SECOND], [THIRD, KAFKA], [OFFER])]
    )

    body, steps = await write(session, settings)

    assert FIRST in body
    assert steps[1].made_by == "qwen3.8-27b on Groq"


async def test_a_short_letter_is_when_it_is_asked_for(
    session: AsyncSession, settings: Settings
) -> None:
    groq = respx.post(GROQ).mock(side_effect=[draft([FIRST, SECOND], [KAFKA])])

    body, _ = await write(session, settings, short=True)

    assert body.count("\n\n") == 3
    assert "two short paragraphs" in asked(groq)[0]["messages"][0]["content"]


async def test_a_model_may_greet_and_mark_its_lines(
    session: AsyncSession, settings: Settings
) -> None:
    respx.post(GROQ).mock(
        side_effect=[
            draft(
                ["Dear hiring team,", f"{FIRST[:-1]} (profile 3) \u2014 **every** day. {SECOND}"],
                [THIRD, KAFKA, OFFER],
                ["Kind regards, Mira"],
            )
        ]
    )

    body, steps = await write(session, settings)

    assert body.startswith(f"Dear Tulva team,\n\n{FIRST[:-1]}, every day. {SECOND}\n\n")
    assert body.count("regards") == 1
    assert steps[2].title == "Checked 5 sentences"


async def test_calls_are_logged_for_the_person(session: AsyncSession, settings: Settings) -> None:
    respx.post(GROQ).mock(side_effect=[draft([FIRST, SECOND], [THIRD, KAFKA], [OFFER])])

    await write(session, settings)

    [call] = await session.scalars(select(ModelCall))
    assert (call.purpose, call.status) == ("write_text", "ok")
