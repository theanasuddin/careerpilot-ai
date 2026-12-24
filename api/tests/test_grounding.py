"""A sentence may only say what its own side's lines say."""

import pytest

from careerpilot.llm.grounding import Line, basis_of

AD = (
    Line("Platform Engineer at Acme in Helsinki"),
    Line("5+ years of running web applications in production, at scale", "Must have"),
    Line("PostgreSQL, with schema isolation and migrations", "Must have"),
    Line("Kubernetes, Terraform and automated testing", "Must have"),
    Line("Master's degree in a technical field", "A plus"),
    Line("Mentor two engineers and lead our security reviews", "The work"),
)
PROFILE = (
    Line("Software Engineer, Some Company (2021-05 to 2024-10)"),
    Line("Tuned PostgreSQL queries for 40 customers.", "Software Engineer, Some Company"),
    Line("Looked after test strategy and automation, some 340 tests.", "Course project"),
    Line("MSc Computer Science, Some University (2019 to 2021)"),
    Line("Python, PostgreSQL, Docker", "Skills"),
)


def about_person(sentence: str, *numbers: int, skills: frozenset[str] = frozenset()) -> object:
    """What the sentence borrowed, or else the numbers of the lines it rests on."""
    named = [PROFILE[number - 1] for number in numbers]
    basis = basis_of(sentence, named, PROFILE, AD, known_skills=skills)
    return basis.unfounded or [PROFILE.index(line) + 1 for line in basis.lines]


@pytest.mark.parametrize(
    ("sentence", "borrowed"),
    [
        ("You tuned PostgreSQL queries with schema isolation.", ("schema", "isolation")),
        ("You ran software in production.", ("production",)),
        ("You tuned queries at scale and mentored engineers.", ("scale", "mentored")),
        ("You use Docker and Kubernetes.", ("Kubernetes",)),
        ("You tuned queries for 5 years.", ("5",)),
        ("You led security work at Acme.", ("led", "security", "acme")),
        # That job ended in October, which isn't ten years.
        ("You tuned queries for 10 years.", ("10",)),
    ],
)
def test_words_from_the_other_side_are_found(sentence: str, borrowed: tuple[str, ...]) -> None:
    assert about_person(sentence, 2) == borrowed


@pytest.mark.parametrize(
    ("sentence", "lines"),
    [
        ("You tuned PostgreSQL queries for 40 customers.", [2]),
        # The model's own words are fine when they aren't the ad's.
        ("You made slow PostgreSQL queries faster.", [2]),
        ("You worked as a software engineer at Some Company.", [1]),
        ("You were at Some Company from 2021-05 to 2024.", [1]),
        # Another form of the same words.
        ("You wrote some 340 automated tests and looked after the test strategy.", [3]),
        ("You have a master's degree in computer science.", [4]),
    ],
)
def test_what_the_lines_say_holds_up(sentence: str, lines: list[int]) -> None:
    assert about_person(sentence, *lines) == lines


def test_a_line_the_model_forgot_is_added() -> None:
    assert about_person("You tuned PostgreSQL queries and know Docker.", 2) == [2, 5]
    assert about_person("You have a course project with 340 tests.", 1) == [1, 3]


def test_skills_that_no_line_shows_can_still_be_known() -> None:
    sentence = "You build web applications."

    assert about_person(sentence, 1) == ("Web development",)
    assert about_person(sentence, 1, skills=frozenset({"web-development"})) == [1]


def test_the_employer_does_not_get_the_persons_words() -> None:
    said = "They want someone who tunes PostgreSQL queries for customers."

    assert basis_of(said, [AD[2]], AD, PROFILE).unfounded == ("tunes", "queries", "customers")
    assert not basis_of("They want PostgreSQL with migrations.", [AD[2]], AD, PROFILE).unfounded


@pytest.mark.parametrize(
    ("sentence", "unfounded"),
    [
        ("Apply by 31 January.", ()),
        ("Apply by January 31st, 2027.", ()),
        ("Apply by the end of January.", ()),
        # The 6 is there, and the day isn't.
        ("Apply by 6 January.", ("6 January",)),
        ("Apply by 31 January 2028.", ("31 January 2028",)),
        ("Of these jobs, 6 may suit you.", ()),
        ("They use Python 3.12.", ()),
    ],
)
def test_a_day_has_to_be_the_same_day(sentence: str, unfounded: tuple[str, ...]) -> None:
    lines = [Line("Hae viimeistään 31.1.2027"), Line("6 years of Python 3.12", "Must have")]
    assert basis_of(sentence, [], lines, ()).unfounded == unfounded
