"""Writing a letter: the draft, the checks, and what happens to sentences that fail one."""

import json
from collections.abc import AsyncIterator, Iterator, Sequence
from copy import deepcopy
from dataclasses import replace
from typing import Any

import httpx
import pytest
import respx
from fastapi import FastAPI
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from landswell.core.config import Settings
from landswell.core.steps import Step
from landswell.db.models import ModelCall
from landswell.letters import reader
from landswell.letters.plan import plan_for
from landswell.letters.write import Writer
from landswell.llm.router import NoModelAvailable
from tests.cv_helpers import CLOUDFLARE, GROQ, model_reply
from tests.letter_helpers import BUSY, draft, grounds, only_reads, reading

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


@pytest.fixture(autouse=True)
def cloudflare() -> Iterator[respx.Route]:
    """Reads every letter, and has nothing to say against it."""
    with respx.mock as net:
        route = respx.post(CLOUDFLARE, name="cloudflare").mock(side_effect=only_reads())
        yield route
        if not route.called:
            net.pop("cloudflare", None)


@pytest.fixture
async def session(db: None, app: FastAPI) -> AsyncIterator[AsyncSession]:
    async with app.state.sessionmaker() as session:
        yield session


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
    groq = respx.post(GROQ).mock(side_effect=[draft([FIRST, SECOND], [THIRD, KAFKA], [OFFER])])
    told: list[list[str]] = []

    async def tell(steps: Sequence[Step]) -> None:
        told.append([step.title for step in steps])

    written = await Writer(session, settings, grounds(), tell=tell).letter("Mira Lind")

    assert written.body == (
        f"Dear Tulva team,\n\n{FIRST} {SECOND}\n\n{THIRD} {KAFKA}\n\n{OFFER}\n\n"
        "Kind regards,\nMira Lind"
    )
    assert written.made_by == "qwen3.8-27b on Groq"
    read = "Read the ad and your profile"
    chose = "Chose what goes in"
    by_the_employer = "Read it the way the employer would"
    assert told[-1] == [
        read, chose, "Wrote a first draft", "Checked 5 sentences", by_the_employer
    ]  # fmt: skip
    assert [read, chose, "Writing a first draft"] in told
    assert [step.found for step in written.steps][2:] == [
        "95 words",
        "All of them hold up.",
        f"No sentence lost the reader. The one to remember: \u201c{FIRST}\u201d",
    ]
    [question] = asked(groq)
    said = question["messages"][1]["content"]
    assert said.startswith("AD\n1. Senior Data Engineer at Tulva Payments Oy in Espoo, Finland\n")
    assert "\n\nPROFILE\n1. Lives in: Tampere, Finland\n" in said
    assert question["temperature"] == 0.6


async def test_a_letter_is_written_from_a_plan(session: AsyncSession, settings: Settings) -> None:
    groq = respx.post(GROQ).mock(return_value=draft([FIRST, SECOND], [THIRD, KAFKA], [OFFER]))
    written = await Writer(session, settings, grounds()).letter("Mira Lind")

    said = asked(groq)[0]["messages"][1]["content"]
    assert said.endswith(f"\n\nTHE PLAN\n{plan_for(grounds())}")
    assert said.endswith("\nGAP: I haven't worked with Apache Kafka yet.")
    assert "NOT DONE YET" not in said
    plan = written.steps[1]
    assert (plan.kind, plan.title, plan.status) == ("plan", "Chose what goes in", "done")
    assert plan.found and plan.found.startswith("It opens with your work at Kuura Retail")
    assert GAP in asked(groq)[0]["messages"][0]["content"]


GAP = "GAP, in a plain sentence such as \"I haven't used"


async def test_a_letter_without_a_gap_isnt_asked_for_one(
    session: AsyncSession, settings: Settings
) -> None:
    own_idea = "I haven't used AI to improve my work yet, only my own intuition."
    groq = respx.post(GROQ).mock(
        side_effect=[draft([FIRST, SECOND], [THIRD, own_idea], [OFFER]), fixes(s4="")]
    )
    written = await Writer(session, settings, replace(grounds(), gap=None)).letter("Mira Lind")

    first, again = asked(groq)
    assert GAP not in first["messages"][0]["content"]
    assert "Nothing about what they haven't done." in first["messages"][0]["content"]
    assert "There's no need to say what you haven't done" in again["messages"][1]["content"]
    assert own_idea not in written.body
    assert written.steps[5].changes[0]["now"] == ""


async def test_the_person_may_say_what_they_havent_done(
    session: AsyncSession, settings: Settings
) -> None:
    said = "I haven't used Kafka at work, and I run it at home."
    groq = respx.post(GROQ).mock(return_value=draft([FIRST, SECOND], [THIRD, KAFKA], [OFFER]))
    written = await Writer(session, settings, grounds(said)).letter("Mira Lind")

    [question] = asked(groq)
    assert GAP not in question["messages"][0]["content"]
    assert "Nothing about what they haven't done." not in question["messages"][0]["content"]
    assert KAFKA in written.body


async def test_without_any_work_the_model_chooses(
    session: AsyncSession, settings: Settings
) -> None:
    groq = respx.post(GROQ).mock(return_value=draft([FIRST, SECOND], [THIRD, KAFKA], [OFFER]))
    there = replace(grounds(), entries=(), missing=grounds().ad[4:5])
    written = await Writer(session, settings, there).letter("Mira Lind")

    said = asked(groq)[0]["messages"][1]["content"]
    assert "THE PLAN" not in said
    assert said.endswith("\n\nNOT DONE YET\nLines 5 of the ad")
    assert "plan" not in [step.kind for step in written.steps]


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
    assert [(step.title, step.found) for step in steps[3:]] == [
        (
            "Checked 6 sentences",
            "1 says more than your profile or the ad, and 1 sounds like a machine.",
        ),
        # Nobody will remember a sentence that's about to go.
        ("Read it the way the employer would", "No sentence lost the reader."),
        ("Wrote 2 sentences again", None),
        ("Checked again", "All of them hold up."),
    ]
    [worn_out, made_up] = steps[5].changes
    assert worn_out["was"] == WORN_OUT
    assert worn_out["why"][0].startswith("\u201cI'm very excited\u201d: Say what interests you")
    assert "Your profile doesn't mention Kubernetes" in " ".join(made_up["why"])
    first, second = asked(groq)
    # The one that writes best isn't the one that fixes best.
    assert (first["model"], second["model"]) == ("qwen/qwen3.8-27b", "openai/gpt-oss-120b")
    to_fix = second["messages"][1]["content"].partition("SENTENCES TO FIX\n")[2]
    assert to_fix.startswith(f"1. {WORN_OUT}\n- ") and f"\n4. {MADE_UP}\n- " in to_fix
    assert FIRST not in to_fix


async def test_a_new_sentence_has_to_be_better(session: AsyncSession, settings: Settings) -> None:
    no_better = fixes(s3="I managed the data team there and kept everything on Kubernetes.")
    groq = respx.post(GROQ).mock(
        side_effect=[draft([FIRST, SECOND, MADE_UP], [THIRD, OFFER]), no_better, no_better]
    )

    body, steps = await write(session, settings)

    assert MADE_UP in body
    assert [(step.title, step.found) for step in steps[-2:]] == [
        ("Tried again", "Nothing better came of it.")
    ] * 2
    # The second try is another model's.
    assert [question["model"] for question in asked(groq)[1:]] == [
        "openai/gpt-oss-120b", "qwen/qwen3.8-27b",
    ]  # fmt: skip


async def test_a_new_sentence_says_something_new(session: AsyncSession, settings: Settings) -> None:
    """Models that run out of things to say write the last good sentence once more."""
    respx.post(GROQ).mock(
        side_effect=[
            draft([FIRST, SECOND, MADE_UP], [THIRD, WORN_OUT, OFFER]),
            fixes(
                s3="A check I wrote in Python stops the pipeline when a number looks wrong.",
                s5=f"{THIRD} Your payment events are what I'd like to work on.",
            ),
        ]
    )

    body, steps = await write(session, settings)

    # What nothing backs up goes, and the half that's new stays.
    assert f"{SECOND}\n\n{THIRD} Your payment events are what I'd like to work on. {OFFER}" in body
    assert [change["now"] for change in steps[5].changes] == [
        "", "Your payment events are what I'd like to work on.",
    ]  # fmt: skip


async def test_what_the_letter_says_twice_goes(session: AsyncSession, settings: Settings) -> None:
    again = "At Kuura I run forty Airflow pipelines, and sales reads the reports they fill."
    respx.post(GROQ).mock(
        side_effect=[draft([FIRST, SECOND], [THIRD, KAFKA], [again, OFFER]), fixes(s5="")]
    )

    body, steps = await write(session, settings)

    assert again not in body and body.count("forty") == 1
    [gone] = steps[5].changes
    assert gone["why"] == ["The letter says this already. Cut it, or tell something new."]


async def test_what_leads_nowhere_goes(session: AsyncSession, settings: Settings) -> None:
    flat = "You run card payments for banks and fintechs."
    respx.post(GROQ).mock(
        side_effect=[draft([FIRST, flat], [SECOND, THIRD], [KAFKA, OFFER]), fixes(s2="")]
    )

    body, steps = await write(session, settings)

    assert f"{FIRST}\n\n{SECOND}" in body
    [gone] = steps[5].changes
    assert gone["why"] == ["They know what they do. Say what it has to do with you, or cut it."]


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
    assert [step.title for step in steps[3:]] == [
        "Checked 6 sentences", "Read it the way the employer would",
        "Wrote 1 sentence again", "Checked again",
        "Wrote 1 sentence again", "Checked again",
    ]  # fmt: skip
    assert steps[5].changes[0]["now"] == ""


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
        ("Chose what goes in", "done"),
        ("No first draft", "failed"),
    ]


async def test_half_a_letter_is_not_enough(session: AsyncSession, settings: Settings) -> None:
    respx.post(GROQ).mock(
        side_effect=[draft([SECOND]), draft([FIRST, SECOND], [THIRD, KAFKA], [OFFER]), reading()]
    )

    body, steps = await write(session, settings)

    assert FIRST in body
    assert steps[2].made_by == "gpt-oss-120b on Groq"


async def test_a_short_letter_is_when_it_is_asked_for(
    session: AsyncSession, settings: Settings
) -> None:
    groq = respx.post(GROQ).mock(side_effect=[draft([FIRST, SECOND], [OFFER])])

    body, _ = await write(session, settings, short=True)

    assert body.count("\n\n") == 3
    assert (
        "Two short paragraphs is what they asked for" in (asked(groq)[0]["messages"][0]["content"])
    )


async def test_the_paragraphs_come_in_their_order(
    session: AsyncSession, settings: Settings
) -> None:
    why = "I haven't used Kafka yet. Payment events are what I'd like to work on."
    text = f"1. {FIRST}\n{SECOND}\n\n2. {THIRD}\n\n3. {why}\n\n\n{OFFER}"
    respx.post(GROQ).mock(return_value=model_reply(text))

    body, _ = await write(session, settings)

    # A model that starts a new line starts a new paragraph.
    assert body.split("\n\n")[1:-1] == [FIRST, SECOND, THIRD, why, OFFER]


async def test_a_model_may_greet_and_mark_its_lines(
    session: AsyncSession, settings: Settings
) -> None:
    respx.post(GROQ).mock(
        side_effect=[
            draft(
                ["Dear hiring team,", f"{FIRST[:-1]} (profile 3) \u2014 **before** nine. {SECOND}"],
                [THIRD, KAFKA, OFFER],
                ["Kind regards, Mira"],
            )
        ]
    )

    body, steps = await write(session, settings)

    assert body.startswith(f"Dear Tulva team,\n\n{FIRST[:-1]}, before nine. {SECOND}\n\n")
    assert body.count("regards") == 1
    assert steps[3].title == "Checked 5 sentences"


async def test_calls_are_logged_for_the_person(session: AsyncSession, settings: Settings) -> None:
    respx.post(GROQ).mock(side_effect=[draft([FIRST, SECOND], [THIRD, KAFKA], [OFFER])])

    await write(session, settings)

    calls = await session.scalars(select(ModelCall).order_by(ModelCall.created_at))
    assert [(call.purpose, call.status) for call in calls] == [
        ("write_text", "ok"), ("read_letter", "ok"),
    ]  # fmt: skip


# Another model reads it

BY_THE_EMPLOYER = "Read it the way the employer would"


async def test_a_sentence_that_loses_the_reader_is_written_again(
    session: AsyncSession, settings: Settings, cloudflare: respx.Route
) -> None:
    asks = "Which numbers does the check look at?"
    cloudflare.mock(side_effect=only_reads(reading((2, "vague", asks), remembers=1)))
    better = "A check I wrote in Python stops a pipeline when the numbers look wrong."
    groq = respx.post(GROQ).mock(
        side_effect=[draft([FIRST, SECOND], [THIRD, KAFKA], [OFFER]), fixes(s2=better)]
    )

    body, steps = await write(session, settings)

    assert f"{FIRST} {better}\n\n" in body
    read, wrote = steps[4], steps[5]
    assert (read.kind, read.title, read.made_by) == (
        "reader", BY_THE_EMPLOYER, "gpt-oss-120b on Cloudflare",
    )  # fmt: skip
    assert read.found == (f"1 sentence lost the reader. The one to remember: \u201c{FIRST}\u201d")
    why = f"A reader at the company would say: \u201c{asks}\u201d"
    assert wrote.changes == [{"was": SECOND, "now": better, "why": [why]}]
    assert why in asked(groq)[1]["messages"][1]["content"]
    # It gets the ad and the letter. The profile isn't in front of an employer either.
    [question] = asked(cloudflare)
    said = question["messages"][1]["content"]
    assert said.startswith("AD\n1. Senior Data Engineer") and "PROFILE" not in said
    assert f"\n\nLETTER\n1. {FIRST}\n2. {SECOND}\n" in said


async def test_the_rules_have_the_last_word(
    session: AsyncSession, settings: Settings, cloudflare: respx.Route
) -> None:
    """A reader who wants to know more doesn't get something made up."""
    cloudflare.mock(side_effect=only_reads(reading((2, "vague", "How many people used it?"))))
    respx.post(GROQ).mock(
        side_effect=[
            draft([FIRST, SECOND], [THIRD, KAFKA], [OFFER]),
            fixes(s2="A check I wrote for 400 people stops the pipeline."),
            # The other model has nothing new to say.
            fixes(s2=SECOND),
        ]
    )

    body, steps = await write(session, settings)

    assert SECOND in body and "400" not in body
    assert [step.title for step in steps[-2:]] == ["Tried again"] * 2


@pytest.mark.parametrize(("what", "gone"), [("anyone", True), ("vague", False), ("unclear", False)])
async def test_what_anyone_could_have_written_may_go(
    session: AsyncSession,
    settings: Settings,
    cloudflare: respx.Route,
    what: reader.What,
    gone: bool,
) -> None:
    said = reading((3, what, "Every other letter says this too."))
    cloudflare.mock(side_effect=only_reads(said))
    respx.post(GROQ).mock(
        side_effect=[
            draft([FIRST, SECOND], [THIRD, KAFKA], [OFFER]), fixes(s3=""), fixes(s3=""),
        ]
    )  # fmt: skip

    body, _ = await write(session, settings)

    assert (THIRD not in body) == gone


@pytest.mark.parametrize(
    ("number", "say"),
    [
        # Said on purpose: a gap, and an offer at the end.
        (4, "Why don't they know Kafka yet?"),
        (5, "What would they show me?"),
        # What the letter leaves out on purpose.
        (2, "I can't tell how enthusiastic they are about the job."),
        (2, "It doesn't say how this matches our need for Snowflake."),
        # There's no such sentence, and no remark.
        (9, "What is this about?"),
        (2, "Hm."),
    ],
)
async def test_some_remarks_are_passed_over(
    session: AsyncSession, settings: Settings, cloudflare: respx.Route, number: int, say: str
) -> None:
    cloudflare.mock(side_effect=only_reads(reading((number, "vague", say))))
    groq = respx.post(GROQ).mock(return_value=draft([FIRST, SECOND], [THIRD, KAFKA], [OFFER]))

    _, steps = await write(session, settings)

    assert (steps[-1].title, groq.call_count) == (BY_THE_EMPLOYER, 1)
    assert steps[-1].found and steps[-1].found.startswith("No sentence lost the reader.")


async def test_nobody_marks_their_own_work(session: AsyncSession, settings: Settings) -> None:
    """The model that wrote it isn't asked what it thinks of it, wherever it runs."""
    groq = respx.post(GROQ).mock(
        side_effect=[BUSY, draft([FIRST, SECOND], [THIRD, KAFKA], [OFFER])]
    )

    _, steps = await write(session, settings)

    assert steps[2].made_by == "gpt-oss-120b on Groq"
    # Qwen is busy, and nobody else is there.
    last = steps[-1]
    assert (last.title, last.status) == ("Nobody else has read it", "failed")
    assert groq.call_count == 2
    assert not {"gpt-oss-120b"} & {
        model.short_name for model in reader.others_than("gpt-oss-120b on Groq")
    }


# Answers to questions in a form

QUESTION = "Which of your projects says most about you?"


async def test_an_answer_has_no_greeting(session: AsyncSession, settings: Settings) -> None:
    groq = respx.post(GROQ).mock(side_effect=[draft([FIRST, SECOND])])

    written = await Writer(session, settings, grounds()).answer(QUESTION, max_chars=1000)

    assert written.body == f"{FIRST} {SECOND}"
    assert written.asks is None
    assert [step.title for step in written.steps] == [
        "Read the question, the ad and your profile",
        "Wrote an answer",
        "Checked 2 sentences",
    ]
    [question] = asked(groq)
    system, user = (message["content"] for message in question["messages"])
    assert user.startswith(f"QUESTION\n{QUESTION}\n\nAD\n1. ")
    assert "The answer has 140 words at most" in system


async def test_an_answer_that_says_too_much_goes_back(
    session: AsyncSession, settings: Settings
) -> None:
    groq = respx.post(GROQ).mock(
        side_effect=[
            draft([FIRST, MADE_UP]),
            fixes(s2="I helped two new developers there."),
        ]
    )

    written = await Writer(session, settings, grounds()).answer(QUESTION)

    assert written.body == f"{FIRST} I helped two new developers there."
    # The one who fixes it has to know what was asked.
    assert asked(groq)[1]["messages"][1]["content"].startswith(f"QUESTION\n{QUESTION}\n\nAD\n")


async def test_an_answer_is_cut_to_fit(session: AsyncSession, settings: Settings) -> None:
    respx.post(GROQ).mock(side_effect=[draft([FIRST, SECOND, THIRD])])
    room = len(f"{FIRST} {SECOND}") + 10

    told: list[Step] = []

    async def tell(steps: Sequence[Step]) -> None:
        told[:] = deepcopy(steps)

    writer = Writer(session, settings, grounds(), tell=tell)
    written = await writer.answer(QUESTION, max_chars=room)

    assert written.body == f"{FIRST} {SECOND}"
    assert THIRD not in written.named
    # What went is there for whoever watches.
    last = told[-1]
    assert (last.title, last.found) == (f"Cut it to {room} characters", "Left out the last one.")
    assert last.changes == [{"was": THIRD, "now": "", "why": []}]


async def test_a_question_that_the_profile_does_not_answer(
    session: AsyncSession, settings: Settings
) -> None:
    ask = "What would you change about the app, and why?"
    respx.post(GROQ).mock(side_effect=[model_reply(f"ASK: {ask}")])

    written = await Writer(session, settings, grounds()).answer("What do you think of our app?")

    assert (written.body, written.asks) == ("", ask)
    assert [(step.title, step.found) for step in written.steps[1:]] == [
        ("Has a question for you", ask)
    ]


async def test_a_quarrel_is_not_for_a_model_to_make_up(
    session: AsyncSession, settings: Settings
) -> None:
    question = "Tell us about a conflict."
    groq = respx.post(GROQ).mock(return_value=draft([FIRST]))

    written = await Writer(session, settings, grounds()).answer(question)
    assert (written.body, written.asks) == (
        "",
        "What was it about, what did you do, and how did it end?",
    )
    assert groq.call_count == 0
    said = grounds().with_own_words("We disagreed about the pipelines.")
    assert (await Writer(session, settings, said).answer(question)).body == FIRST


async def test_one_gap_is_enough_for_a_letter(session: AsyncSession, settings: Settings) -> None:
    gap, more = "I haven't used Kafka yet.", "I haven't used Terraform or Kubernetes either."
    paragraphs = ([FIRST, SECOND], [gap, more, THIRD], [OFFER])
    respx.post(GROQ).mock(side_effect=[draft(*paragraphs), fixes(s4="")])

    body, _ = await write(session, settings)

    assert gap in body and more not in body


async def test_which_project_to_tell_about_is_not_a_question_for_the_person(
    session: AsyncSession, settings: Settings
) -> None:
    which = model_reply("ASK: Which project are you proudest of?")
    respx.post(GROQ).mock(side_effect=[which, draft([FIRST]), which, which])

    written = await Writer(session, settings, grounds()).answer(QUESTION)
    assert (written.body, written.made_by) == (FIRST, "gpt-oss-120b on Groq")
    # When two of them want to know, it's worth asking.
    written = await Writer(session, settings, grounds()).answer(QUESTION)
    assert (written.body, written.asks) == ("", "Which project are you proudest of?")


async def test_nothing_true_is_left_of_an_answer(session: AsyncSession, settings: Settings) -> None:
    respx.post(GROQ).mock(side_effect=[draft([MADE_UP]), fixes(s1="")])

    written = await Writer(session, settings, grounds()).answer(QUESTION)

    assert written.body == ""
    assert written.asks == "Nothing on your profile answers this yet. What would you say?"


async def test_a_model_that_says_nothing_is_passed_over(
    session: AsyncSession, settings: Settings
) -> None:
    link = model_reply("ASK: See https://example.com?")
    respx.post(GROQ).mock(side_effect=[link, draft([FIRST])])

    written = await Writer(session, settings, grounds()).answer(QUESTION)

    assert written.body == FIRST
    assert written.made_by == "gpt-oss-120b on Groq"


async def test_no_model_has_an_answer(session: AsyncSession, settings: Settings) -> None:
    respx.post(GROQ).mock(return_value=BUSY)
    respx.post(CLOUDFLARE).mock(return_value=BUSY)
    writer = Writer(session, settings, grounds())

    with pytest.raises(NoModelAvailable):
        await writer.answer(QUESTION)

    assert [step.title for step in writer.steps][-1] == "No answer"


async def test_the_question_counts_as_the_employers_words(
    session: AsyncSession, settings: Settings
) -> None:
    """ "What do you like about fintech?" may be answered with that word."""
    fintech = "Your fintech customers need numbers they can trust."
    respx.post(GROQ).mock(side_effect=[draft([FIRST, fintech])])

    written = await Writer(session, settings, grounds()).answer(
        "What do you like about our fintech customers and their numbers they trust?"
    )

    assert written.body == f"{FIRST} {fintech}"
