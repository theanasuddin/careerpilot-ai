"""What's left of a sentence when only a part of it goes."""

import pytest

from landswell.letters.review import is_another
from landswell.letters.shorter import shorter


@pytest.mark.parametrize(
    ("sentence", "left"),
    [
        # The end goes, at the next thought before anything smaller.
        ("I cut the search from 2 s to 300 ms, so nobody waits for it any more.",
         "I cut the search from 2 s to 300 ms."),
        ("At Havu I built the checks that stop a run, which taught me patience.",
         "At Havu I built the checks that stop a run."),
        ("Since August 2024 I've built the booking page for shared saunas, and people like it.",
         "Since August 2024 I've built the booking page for shared saunas."),
        ("When a number looks wrong, the checks stop the run, and sales never sees it.",
         "When a number looks wrong, the checks stop the run."),
        ("In July your harbours are full, so the search has to be quick then.",
         "In July your harbours are full."),
        ("I'd like to start with the reports that are late, and fix them before the season.",
         "I'd like to start with the reports that are late."),
        ("I built the page with React and TypeScript in 2023.",
         "I built the page with React and TypeScript."),
        ("I run forty pipelines in Airflow, dbt and Kafka.", "I run forty pipelines in Airflow."),
    ],
)  # fmt: skip
def test_the_end_goes_first(sentence: str, left: str) -> None:
    assert left in shorter(sentence)[:2]


@pytest.mark.parametrize(
    ("sentence", "never"),
    [
        # A number needs both of its ends, and a no has to stay whole.
        ("I cut the order search on the page from 2 s to 300 ms.", "from 2 s."),
        ("I haven't worked with streams of events in Kafka yet.", "with streams of events."),
        # What's shared stays with what it belongs to.
        ("I fill the sales and stock reports every night before six.", "the sales."),
        ("I used Python, Go and SQL for the checks.", "Python."),
        # "And they went" isn't a thought, and neither is half of one.
        ("I moved the reports to Power BI, and they went out on time.", "and they went."),
        ("The run stops, and when a number looks wrong, I get a message.", "looks wrong."),
    ],
)
def test_what_belongs_together_stays_together(sentence: str, never: str) -> None:
    assert not [each for each in shorter(sentence) if each.endswith(never)]


def test_the_beginning_can_go_too() -> None:
    said = "With years of leading teams, I run forty pipelines a night at Havu."
    assert "I run forty pipelines a night at Havu." in shorter(said)
    # What looks back needs what it looks back at.
    said = "Forty pipelines fill the reports for sales, and I run them every single night."
    assert shorter(said) == ["Forty pipelines fill the reports for sales."]


@pytest.mark.parametrize(
    "sentence",
    [
        "Your harbours are full in July.",
        "I'm very excited about your company.",
        "What happens to a booking when two people want it, and who gets it?",
    ],
)
def test_some_sentences_are_as_short_as_they_get(sentence: str) -> None:
    """Too short to lose anything, or a question, which would ask something else."""
    assert shorter(sentence) == []


THEIRS = "Your harbours are full on a warm Friday in July, and the system has to hold."


@pytest.mark.parametrize(
    ("new", "another"),
    [
        ("Your harbours are full on a warm Friday in July.", False),
        ("On a warm Friday in July your harbours are full.", False),
        # They can't have done what the reader does.
        ("I built the booking service that handles the busy Friday bookings.", True),
        ("Nobody had to wait on a warm Friday in July.", True),
        ("Everyone there could see on a Friday whether it held.", True),
        ("Our harbours are full on a warm Friday in July.", True),
        # A sentence that sounded like a person, in the words of a report.
        ("Your harbours face performance bottlenecks on a warm Friday in July.", True),
        # Twice as long isn't put right.
        (f"{THEIRS[:-1]}, whoever books, whatever they book, and however many of them there are.",
         True),
    ],
)  # fmt: skip
def test_a_corrected_sentence_is_the_same_one(new: str, another: bool) -> None:
    assert is_another(new, THEIRS, "Tulva Payments Oy") == another


def test_what_was_there_before_is_no_reason() -> None:
    """Someone who wrote about bottlenecks may go on doing it, and so may a "we"."""
    old = "We found the bottleneck in the search and fixed it in a week."
    assert not is_another("We found the bottleneck in the search.", old, "Tulva Payments Oy")
    old = "The search was slow, and nobody had looked at it for years."
    assert not is_another("The search was slow.", old, "Tulva Payments Oy")
