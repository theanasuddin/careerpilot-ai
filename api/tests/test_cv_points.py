"""Which lines of a CV make up each point, also when the model groups them wrongly."""

from typing import Any

import pytest

from careerpilot.documents.draft import DraftItem
from careerpilot.documents.reader import CvAnswer, build_draft
from careerpilot.profile.shapes import MAX_HIGHLIGHT
from tests.cv_helpers import entry


def read(cv: str, *, wrapped: bool = True, **answer: Any) -> list[DraftItem]:
    return build_draft(
        CvAnswer.model_validate(answer), cv.split("\n"), [], "en", wrapped=wrapped
    ).items


FERRIES = """\
Experience
Backend Developer Mar 2021 \u2013 Present
Ferry Line Oy Turku, Finland
\u2022 Moved the booking service from PHP to Kotlin, which cut the time to load a full summer
timetable from four seconds to half a second
\u2022 Wrote the integration tests that run before every release
\u2022 Planned the on-call rota for a team of six, with a short handover in writing every Monday and
Friday
Certifications & Awards
Scrum Master, 2022"""


@pytest.mark.parametrize(
    ("lines", "points"),
    [
        ("2-8", ["4-5", "6", "7-8"]),
        ("2-8", ["4", "5", "6", "7", "8"]),
        ("2-8", ["4-6", "7-8"]),
        ("2-8", ["4", "6", "7"]),
        ("2-7", ["4-5", "6", "7"]),
        ("2-8", ["2-3", "4-5", "6", "7-8"]),
        ("2-8", ["3", "4-5", "6", "7-8"]),
        ("2-9", ["4-5", "6", "7-9"]),
        ("2-8", []),
        ("2-3", []),
        ("2-5", ["4-5"]),
        (None, ["4-5", "6", "7-8"]),
    ],
)
def test_bullets_decide_where_a_point_starts(lines: str | None, points: list[str]) -> None:
    job = entry(
        "Backend Developer",
        "Ferry Line Oy",
        location="Turku, Finland",
        start="2021-03",
        ongoing=True,
        lines=lines,
        points=points,
    )
    assert read(FERRIES, experience=[job])[0].highlights == [
        "Moved the booking service from PHP to Kotlin, which cut the time to load a full summer "
        "timetable from four seconds to half a second",
        "Wrote the integration tests that run before every release",
        "Planned the on-call rota for a team of six, with a short handover in writing every "
        "Monday and Friday",
    ]


def test_text_next_to_a_name_is_kept() -> None:
    cv = """\
Projects
\u2022 Tram Times (Go, Redis): shows when the next tram leaves, for every stop in the city that
has a screen of its own.
\u2022 Seed Swap \u2013 a lending library for garden seeds
\u2022 pandas-tide
Volunteering
Mentor, Girls Code Oulu: weekly maths help for pupils who want to 2023 \u2013 2024
study engineering
Treasurer, Junction ry (120 members) 2022"""
    projects = [
        entry("Tram Times", lines="2-3", points=["3"]),
        entry("Seed Swap", lines="4"),
        entry("pandas-tide", lines="5", points=["5"]),
    ]
    roles = [
        entry("Mentor", "Girls Code Oulu", start="2023", end="2024", lines="7", points=[]),
        entry("Treasurer", "Junction ry", end="2022", lines="9", points=["9"]),
    ]

    items = read(cv, projects=projects, volunteering=roles)

    assert [item.highlights for item in items] == [
        [
            "Go, Redis: shows when the next tram leaves, for every stop in the city that has a "
            "screen of its own."
        ],
        ["A lending library for garden seeds"],
        [],
        ["Weekly maths help for pupils who want to study engineering"],
        ["120 members"],
    ]


def test_what_is_no_point() -> None:
    cv = """\
Data Analyst (Part-time)
City of Oulu, Oulu, Finland, 03/2020 - 5/2021, full-time
Streets and parks department
\u2022 Counted cyclists
AWS Developer (2023) | Scrum Master (2024)"""
    job = entry(
        "Data Analyst",
        "City of Oulu",
        location="Oulu, Finland",
        start="2020-03",
        end="2021-05",
        lines="1-4",
        points=["1-2", "4"],
    )
    certificates = [
        entry("AWS Developer", end="2023", lines="5", points=["5"]),
        entry("Scrum Master", end="2024", lines="5", points=["5"]),
    ]

    items = read(cv, experience=[job], certificates=certificates)

    assert [item.highlights for item in items] == [["Counted cyclists"], [], []]


def test_a_pdf_without_bullets() -> None:
    cv = """\
Tester with six years in games, from tablet puzzles for children to a racing game that runs on
three consoles. I like small teams, short release cycles and players who write long bug reports
in all capitals.
QA Engineer, Nordic Games Oy
Wrote the checks that every build of the game passes before it goes to players, and the pages
that show their results to the whole studio.
Ran the beta programme with 400 players.
Trained two new colleagues."""
    job = entry("QA Engineer", "Nordic Games Oy", lines="4-8")
    points = [
        "Wrote the checks that every build of the game passes before it goes to players, and the "
        "pages that show their results to the whole studio.",
        "Ran the beta programme with 400 players.",
        "Trained two new colleagues.",
    ]

    for said in ("5-6 7 8", "5 6 7 8", "5 7 8", "5-7 8", "5-6 8", ""):
        answer = job | {"points": said.split()}
        assert read(cv, experience=[answer])[0].highlights == points, said


def test_a_paragraph_in_word_is_a_line_of_its_own() -> None:
    cv = """\
QA Engineer, Nordic Games Oy
Wrote the checks that every build of the game passes before it goes to players and testers
Ran the beta programme with 400 players in the Nordic countries for all three of the games
Trained two new colleagues"""
    job = entry("QA Engineer", "Nordic Games Oy", lines="1-4", points=["2", "3", "4"])

    result = read(cv, wrapped=False, experience=[job])[0].highlights

    assert result == cv.split("\n")[1:]


def test_an_entry_ends_where_the_next_one_starts() -> None:
    cv = """\
Data Engineer, Nordpay Oy
\u2022 Loaded 40 sources every night
Data Analyst, Lumo Health Oy
\u2022 Built the first sales reports"""
    jobs = [
        entry("Data Engineer", "Nordpay Oy", lines="1-4", points=["2-4"]),
        entry("Data Analyst", "Lumo Health Oy", lines="3-4", points=["4"]),
    ]

    items = read(cv, experience=jobs)

    assert [item.highlights for item in items] == [
        ["Loaded 40 sources every night"],
        ["Built the first sales reports"],
    ]


def test_a_very_long_paragraph_becomes_several_points() -> None:
    sentence = "Kept the ticket machines of the whole region running through the winter. "
    cv = f"Technician, Ferry Line Oy\n{sentence * 20}"
    job = entry("Technician", "Ferry Line Oy", lines="1-2", points=["2"])

    points = read(cv, wrapped=False, experience=[job])[0].highlights

    assert len(points) == 2
    assert all(len(point) <= MAX_HIGHLIGHT and point.endswith("winter.") for point in points)
    assert " ".join(points) == (sentence * 20).strip()
