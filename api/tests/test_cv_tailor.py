"""A model's part in getting a CV ready: what it's asked, and what happens to wordings that say
more than the profile."""

import json
from collections.abc import AsyncIterator, Iterator, Sequence

import pytest
import respx
from fastapi import FastAPI
from sqlalchemy.ext.asyncio import AsyncSession

from careerpilot.core.config import Settings
from careerpilot.core.steps import Step
from careerpilot.cv.changes import Change, key_of
from careerpilot.cv.tailor import Tailor, _headline  # pyright: ignore[reportPrivateUsage]
from careerpilot.letters.sources import BothSides
from careerpilot.llm.router import NoModelAvailable
from tests.cv_helpers import CLOUDFLARE, GROQ
from tests.letter_helpers import BUSY
from tests.tailor_helpers import (
    COURIERS,
    DEGREE,
    FEED,
    KUURA,
    LOIMU,
    NIGHTLY,
    PIPELINES,
    SEARCH,
    TESTS,
    change,
    in_finnish,
    mira_parts,
    sides,
    tailored,
    wordings,
)

pytestmark = pytest.mark.db

HEADLINE = "Data engineer, Airflow and dbt"
SUMMARY = (
    "I build data pipelines, and I have five years of work behind me.",
    "At Kuura Retail I run forty of them in Airflow every night, and they fill the sales reports.",
)
CHECKS = "Built data quality checks in Python that stop a pipeline when the numbers look wrong."
CI = "Set up CI/CD tests that run in GitHub Actions on every change."
# The lines of the CV as a model gets them.
HEADLINE_NOW, RUNS, CHECK, COURIER, INDEX, RUN_TESTS = 2, 7, 9, 11, 12, 13


@pytest.fixture(autouse=True)
def providers() -> Iterator[None]:
    with respx.mock:
        yield


@pytest.fixture
async def session(db: None, app: FastAPI) -> AsyncIterator[AsyncSession]:
    async with app.state.sessionmaker() as session:
        yield session


async def look(
    session: AsyncSession, settings: Settings, both: BothSides | None = None, *settled: Change
) -> tuple[dict[str, Change], list[Step]]:
    """The changes by their kind, or by their old text for a line. And the steps after the
    first one."""
    tailor = Tailor(session, settings, both or sides(), settled=settled)
    await tailor.look()
    found = {each.was if each.kind == "line" else each.kind: each for each in tailor.changes}
    return found, tailor.steps[1:]


def asked(route: respx.Route) -> list[str]:
    """What the models got to read."""
    return [json.loads(call.request.content)["messages"][1]["content"] for call in route.calls]


def said(steps: Sequence[Step]) -> list[tuple[str, str | None]]:
    return [(step.title, step.found) for step in steps]


async def test_a_headline_a_summary_and_a_clearer_line(
    session: AsyncSession, settings: Settings
) -> None:
    groq = respx.post(GROQ).mock(
        return_value=tailored(f"{HEADLINE}.", SUMMARY, {CHECK: f"\u2022 {CHECKS}"})
    )
    told: list[tuple[str, list[str]]] = []

    async def tell(steps: Sequence[Step], changes: Sequence[Change]) -> None:
        told.append((steps[-1].title, [each.kind for each in changes]))

    tailor = Tailor(session, settings, sides(), tell=tell)
    await tailor.look()

    headline, summary, line, skills = tailor.changes
    assert (headline.kind, headline.was, headline.text) == ("headline", "Data engineer", HEADLINE)
    assert headline.why == "It names Apache Airflow and dbt, which the ad asks for."
    assert [each.where for each in headline.ad] == ["The work"]
    assert (summary.before, summary.text) == ((), " ".join(SUMMARY))
    assert (line.was, line.text, line.entry) == (NIGHTLY, CHECKS, key_of(KUURA))
    assert line.why == "It names data quality, which the ad asks for."
    assert line.doubts == (
        "Your profile doesn't say \u201cdata quality\u201d. Is that what this was?",
    )
    assert skills.kind == "skills"
    assert tailor.made_by == "gpt-oss-120b on Groq"
    # What the rules found is there from the start.
    assert told[2] == ("Writing a headline, a summary and clearer lines", ["skills"])
    assert said(tailor.steps) == [
        (
            "Read the ad and your CV",
            "10 lines of the ad and 16 of your CV. The ad asks for 5 skills, and you have 4. "
            "1 suggestion about what goes first.",
        ),
        ("Wrote a headline, a summary and 1 clearer line", None),
        ("Checked 4 new sentences and lines", "All of them hold up."),
    ]
    [question] = asked(groq)
    assert question.startswith("AD\n1. Senior Data Engineer at Tulva Payments Oy in Espoo, Fin")
    assert "\n\nCV\n1. Lives in: Tampere, Finland\n2. Headline: Data engineer\n3. Skills: " in (
        question
    )
    assert f"\n6. Data engineer, Kuura Retail (since March 2024)\n{RUNS}. {PIPELINES}\n" in question
    assert f"\n{RUN_TESTS}. {TESTS}\n14. Bus times on a map (2023)\n" in question
    assert question.endswith("\n\nNOT ON THE CV\nLines 8 of the ad")
    assert "mira@example.com" not in question


async def test_a_model_sees_what_is_on_this_cv(session: AsyncSession, settings: Settings) -> None:
    groq = respx.post(GROQ).mock(return_value=tailored())
    both = sides(of=mira_parts(KUURA, LOIMU, FEED, DEGREE))
    out = change("left_out", LOIMU.title, entry=key_of(LOIMU))
    await look(session, settings, both, out)
    await look(session, settings, both, change("put_on", FEED.title, entry=key_of(FEED)))
    first, second = asked(groq)
    assert COURIERS not in first and "Order feed" not in first
    assert COURIERS in second and "Order feed (2018)" in second


@pytest.mark.parametrize(
    ("said", "headline"),
    [
        ("Software developer Python Docker", "Software developer, Python and Docker"),
        ("Headline: data engineer | Airflow | dbt | SQL", "Data engineer, Airflow, dbt and SQL"),
        ("Data engineer, Airflow dbt.", "Data engineer, Airflow and dbt"),
        ("Data engineer, Airflow and dbt", "Data engineer, Airflow and dbt"),
        ("Backend developer with Kotlin", "Backend developer with Kotlin"),
        ("Python developer", "Python developer"),
        ("", ""),
    ],
)
def test_a_headline_gets_its_commas(said: str, headline: str) -> None:
    assert _headline(said) == headline


async def test_what_says_too_much_is_written_again_or_left_out(
    session: AsyncSession, settings: Settings
) -> None:
    groq = respx.post(GROQ).mock(
        side_effect=[
            tailored(
                "Senior data engineer, Kafka expert",
                [SUMMARY[0], "I would love to join your team.", SUMMARY[1]],
                {
                    RUNS: "Run 50 data pipelines in Airflow for the sales reports.",
                    COURIER: "Built REST APIs in Kotlin for the courier app with CI/CD.",
                    RUN_TESTS: CI,
                },
            ),
            wordings(
                n1=HEADLINE,
                n2="",
                n3="Run 40 nightly data pipelines in Airflow that fill the sales reports.",
                n4="Built REST APIs in Kotlin and Spring Boot with Kafka and CI/CD.",
                n9="Nobody asked for this.",
            ),
        ]
    )

    found, steps = await look(session, settings)

    assert found["headline"].text == HEADLINE
    assert found["summary"].text == " ".join(SUMMARY)
    assert found[PIPELINES].text.startswith("Run 40 nightly data pipelines in Airflow")
    assert found[TESTS].text == CI and found[TESTS].doubts == ()
    assert COURIERS not in found
    assert said(steps) == [
        ("Wrote a headline, a summary and 3 clearer lines", None),
        ("Checked 7 new sentences and lines", "4 don't hold up."),
        ("Wrote 4 of them again", "2 still aren't right, so they're left out."),
    ]
    headline, wish, count, courier = steps[-1].changes
    assert (headline["now"], headline["why"]) == (
        HEADLINE,
        ["Your profile doesn't mention Apache Kafka or senior."],
    )
    assert (wish["now"], wish["why"][0]) == ("", "It's a wish. That belongs in the letter.")
    assert count["why"] == [
        "This part of your profile doesn't mention 50.",
        "It leaves out 40, which the old line has.",
    ]
    assert courier["why"] == ["It leaves out Spring Boot, which the old line has."]
    assert courier["now"] == ""
    _, again = asked(groq)
    assert "\n\nNEW WORDINGS\n1. Headline: Senior data engineer, Kafka expert\n- Your " in again
    assert f"\n3. Instead of \u201c{PIPELINES}\u201d: Run 50 data pipelines in " in again


async def test_other_words_alone_are_not_a_change(
    session: AsyncSession, settings: Settings
) -> None:
    """A line has to name something more that the ad looks for."""
    respx.post(GROQ).mock(
        return_value=tailored(
            "data engineer",
            [],
            {
                RUNS: "Operate 40 Airflow pipelines each night, feeding the sales reports.",
                INDEX: SEARCH,
                HEADLINE_NOW: "Data engineer with Kafka",
                99: "Nothing stands there.",
            },
        )
    )
    found, steps = await look(session, settings)
    assert list(found) == ["skills"]
    assert said(steps) == [("Found nothing to say better", None)]


async def test_a_summary_keeps_the_sentences_that_were_there(
    session: AsyncSession, settings: Settings
) -> None:
    respx.post(GROQ).mock(return_value=tailored(HEADLINE, SUMMARY))
    both = sides(headline=HEADLINE, summary=SUMMARY[0])
    found, _ = await look(session, settings, both)
    assert "headline" not in found
    assert (found["summary"].was, found["summary"].text) == (SUMMARY[0], " ".join(SUMMARY))

    found, _ = await look(
        session, settings, sides(headline="Data person", summary=" ".join(SUMMARY))
    )
    assert "summary" not in found and found["headline"].text == HEADLINE


async def test_a_sentence_that_leans_on_one_that_is_gone_goes_too(
    session: AsyncSession, settings: Settings
) -> None:
    respx.post(GROQ).mock(
        side_effect=[
            tailored("", [*SUMMARY, "I ran Kubernetes for a bank.", "It never went down."]),
            wordings(),
        ]
    )
    found, _ = await look(session, settings)
    assert found["summary"].text == " ".join(SUMMARY)


async def test_what_they_have_settled_is_left_alone(
    session: AsyncSession, settings: Settings
) -> None:
    groq = respx.post(GROQ).mock(
        return_value=tailored(HEADLINE, SUMMARY, {CHECK: CHECKS, RUN_TESTS: CI})
    )
    settled = [
        change("headline", "Data engineer", "Pipeline person", by_hand=True),
        change("line", NIGHTLY, CHECKS, entry=key_of(KUURA), state="skipped"),
        change("skills", ("Python",), ("Python",), state="skipped"),
    ]
    found, steps = await look(session, settings, None, *settled)
    assert list(found) == ["summary", TESTS]
    assert found[TESTS].entry == key_of(LOIMU)
    assert steps[0].title == "Wrote a summary and 1 clearer line"
    [question] = asked(groq)
    assert question.endswith(f"\n\nSETTLED\nThe headline and line {CHECK} of the CV")


async def test_the_wording_of_a_cv_in_finnish_stays(
    session: AsyncSession, settings: Settings
) -> None:
    groq = respx.post(GROQ).mock(return_value=tailored(HEADLINE))
    both = sides(of=in_finnish(), headline="Data-insinööri")
    found, steps = await look(session, settings, both)
    assert {each.kind for each in found.values()} == {"skills", "points"}
    why = "New lines would come in English, and your CV isn't in it."
    assert said(steps) == [("Left your wording alone", why)]
    assert not groq.called


async def test_the_rules_found_something_when_no_model_answers(
    session: AsyncSession, settings: Settings
) -> None:
    respx.post(GROQ).mock(return_value=BUSY)
    respx.post(CLOUDFLARE).mock(return_value=BUSY)
    tailor = Tailor(session, settings, sides())
    with pytest.raises(NoModelAvailable):
        await tailor.look()
    assert [each.kind for each in tailor.changes] == ["skills"]
    assert (tailor.steps[-1].status, tailor.steps[-1].title) == ("failed", "Nothing in new words")


async def test_what_holds_up_stays_when_there_is_no_second_answer(
    session: AsyncSession, settings: Settings
) -> None:
    respx.post(GROQ).mock(
        side_effect=[tailored(HEADLINE, ["I ran Kubernetes for a bank."]), BUSY, BUSY, BUSY]
    )
    respx.post(CLOUDFLARE).mock(return_value=BUSY)
    found, steps = await look(session, settings)
    assert set(found) == {"headline", "skills"}
    assert said(steps)[-1] == ("Left out 1", "Every model is busy right now.")
