"""What an ad wants done, told apart from what else it says, and said the way a person says it."""

import pytest

from landswell.interviews.duties import asked_about, duties_in, in_short, shown_by
from landswell.reading.blocks import states_a_fact
from tests.tailor_helpers import sides


@pytest.mark.parametrize(
    ("line", "form", "said"),
    [
        ("Build and run our data pipelines.", "do", "build and run our data pipelines"),
        ("Designing APIs that partners use", "doing", "designing APIs that partners use"),
        ("You will also keep the reports honest", "do", "keep the reports honest"),
        ("In this role, you'll own the search index.", "do", "own the search index"),
        (
            "You\u2019re responsible for the nightly jobs",
            "do",
            "be responsible for the nightly jobs",
        ),
        ("You'll have the chance to work with maps", "do", "work with maps"),
        ("Proactively look for slow queries", "do", "proactively look for slow queries"),
        ("Being part of the on-call rota", "do", "be part of the on-call rota"),
        ("Test the whole chain before a release", "do", "test the whole chain before a release"),
        # Things, not deeds.
        ("Test automation for our web shop", "words", "Test automation for our web shop"),
        ("Support for ferries and buses", "words", "Support for ferries and buses"),
        ("Daily contact with our drivers", "words", "Daily contact with our drivers"),
        ("Kehität tietoalustaamme tiimin kanssa", "words", "Kehität tietoalustaamme tiimin kanssa"),
    ],
)
def test_what_goes_after_you_would(line: str, form: str, said: str) -> None:
    work = in_short(line)
    assert (work.form, work.text) == (form, said)


@pytest.mark.parametrize(
    ("line", "said"),
    [
        (
            "You will build agent-ready data foundations and governed data products, ensuring that "
            "metadata, data lineage, quality rules and access policies are in place from the start",
            "build agent-ready data foundations and governed data products",
        ),
        # What stands before the colon is a heading here,
        (
            "Agentic investigation. Own the part of the system that finds out why a ferry is late.",
            "own the part of the system that finds out why a ferry is late",
        ),
        ("Set the bar: Define what good code is for us", "define what good code is for us"),
        # and here it's the whole story.
        (
            "Find and ship savings across AWS and GCP: Look at bills, usage and trends every week.",
            "find and ship savings across AWS and GCP",
        ),
        (
            "Use tools (e.g. Terraform, Pulumi) to describe our servers",
            "use tools to describe our servers",
        ),
        # A list doesn't break off in the middle, and neither does "how to".
        (
            "Work with the teams for tickets, timetables, payments, refunds, prices, seats, meals, "
            "cabins and cars, and tell each of them early what the numbers say about their part",
            "work with the teams for tickets, timetables, payments, refunds, prices, seats, meals, "
            "cabins and cars",
        ),
    ],
)
def test_a_long_line_stops_where_a_thought_ends(line: str, said: str) -> None:
    assert in_short(line).text == said


def test_a_line_without_a_place_to_stop() -> None:
    line = "Keep " + "payments, refunds, " * 8 + "and prices in order"
    said = in_short(line).text
    assert said.endswith("\u2026") and len(said) <= 111


def test_three_duties_ask_in_three_ways() -> None:
    line = "Build the pipelines behind our reports"
    asked = [asked_about(line, turn) for turn in range(4)]
    assert asked[0] == (
        "Here you'd build the pipelines behind our reports. What have you done that comes closest?"
    )
    assert len(set(asked)) == 3
    assert asked_about("Nightly jobs that never fail", 0) == (
        "Tell us about something you've done that comes close to this: "
        "\u201cNightly jobs that never fail\u201d."
    )
    assert shown_by("5 years with Python.") == (
        "We're looking for this: \u201c5 years with Python\u201d. What shows that in you?"
    )


@pytest.mark.parametrize(
    "line",
    [
        "Reports to: Head of Data",
        "Workplace model: Hybrid, two days in Tampere",
        "Type of Contract: Permanent",
        "Department: Engineering",
        "Employment is subject to a security screening",
        "Please note that we only read applications in English",
        "Sijainti: Oulu",
    ],
)
def test_facts_arent_work(line: str) -> None:
    assert states_a_fact(line)


@pytest.mark.parametrize(
    "line",
    [
        "Report to the board on how the numbers move",
        "Position our products for engineers",
        "Own the roadmap: decide what comes next",
        "Travel to our customers in Lapland",
    ],
)
def test_work_isnt_a_fact(line: str) -> None:
    assert not states_a_fact(line)


def test_whats_left_out_of_the_work() -> None:
    both = sides()
    both.job.title = "Data engineer"
    both.job.description_html = (
        "<h3>The role</h3><ul><li>Data Engineer, Payments</li><li>Reports to: Head of Data</li>"
        "<li>We believe in good coffee and long walks</li><li>Strong knowledge of SQL</li>"
        "<li>Run the nightly jobs for payments</li><li>Help finance trust its numbers</li></ul>"
    )
    assert [line.text for line in duties_in(both)] == [
        "Run the nightly jobs for payments",
        "Help finance trust its numbers",
    ]
    # An ad with nothing else keeps what it has.
    both.job.description_html = (
        "<h3>The role</h3><ul><li>We build maps for hikers and skiers</li>"
        "<li>Our team is small and curious</li></ul>"
    )
    assert len(duties_in(both)) == 2
