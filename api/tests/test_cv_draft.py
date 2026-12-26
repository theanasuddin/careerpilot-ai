"""Turning a model's answer, or our own rules, into a draft that only says what the CV says."""

from typing import Any

import pytest

from landswell.documents.draft import (
    Draft,
    LineRange,
    copy_lines,
    draft_from_rules,
    parse_range,
    read_spoken_languages,
)
from landswell.documents.extract import extract
from landswell.documents.headings import cv_language
from landswell.documents.reader import CvAnswer, build_draft, number_lines
from tests.cv_helpers import JUDE, cv, entry

CV = extract(cv("two_columns.pdf"))
LINES = CV.text.split("\n")


def draft(**changes: Any) -> Draft:
    answer = CvAnswer.model_validate(JUDE | changes)
    return build_draft(answer, LINES, CV.links, "en", wrapped=True)


def test_the_model_sees_numbered_lines_without_contact_details() -> None:
    prompt = number_lines(LINES)

    assert "2| Berlin, Germany\n3| [phone]\n4| [email]\n5| [link]\n" in prompt
    assert "okafor@" not in prompt
    assert "2345" not in prompt


def test_the_wording_comes_from_the_cv() -> None:
    result = draft()

    assert result.full_name == "Jude Okafor"
    # The model never saw it, so the rules read it.
    assert result.phone == "+49 151 2345 6789"
    assert result.summary == (
        "Data engineer with six years of experience building batch and streaming pipelines for "
        "retail and energy companies."
    )
    job = result.items[0]
    assert (job.kind, job.title, job.organization) == (
        "experience",
        "Data Engineer",
        "Stromwerk GmbH",
    )
    assert (job.start_date, job.end_date, job.is_current) == ("2022-01", None, True)
    assert job.highlights == [
        "Designed the lakehouse for smart meter data: 2.1 billion readings a month on GCP, with "
        "data-quality checks that catch late files before the morning report.",
        "Replaced 140 hand-written SQL scripts with a tested dbt project.",
    ]
    assert job.lines == LineRange(first=24, last=29)
    assert result.unsure == []
    assert all(item.unsure == [] for item in result.items)


def test_projects_get_their_link_and_lose_the_repeated_title() -> None:
    result = draft()

    project = next(item for item in result.items if item.kind == "project")
    assert project.url == "https://github.com/jokafor/pollenwatch"
    assert project.highlights[0].startswith("A daily pollen forecast for Berlin")
    assert result.links == ["https://jokafor.dev"]


def test_a_description_next_to_a_projects_name_becomes_a_point() -> None:
    whole = " ".join(LINES[36:38])
    thesis = "Master's thesis: Finding faults in paper machines with sound"
    result = draft(projects=[entry(whole, lines="37-38"), entry(thesis), entry("EduChat: a tutor")])

    projects = [item for item in result.items if item.kind == "project"]
    assert projects[0].title == "Pollenwatch"
    assert projects[0].highlights == [whole.replace("Pollenwatch: a", "A")]
    assert projects[0].unsure == []
    assert [project.title for project in projects[1:]] == [thesis, "EduChat: a tutor"]


def test_skills_need_to_be_in_the_cv() -> None:
    skills = draft().skills

    assert "Kubernetes" not in skills  # The model made it up.
    assert skills[:3] == ["Python", "SQL", "dbt"]
    assert "Apache Airflow" in skills  # The catalog's spelling.
    assert "Terraform" in skills  # The model left it out.


def test_skills_in_brackets_stand_on_their_own() -> None:
    lines = ["AWS (Lambda, DynamoDB), Python (advanced), Testing (unit and load)"]
    answer = CvAnswer(
        skills=["AWS (Lambda, DynamoDB)", "Python (advanced)", "Testing (unit and load)"]
    )
    skills = build_draft(answer, lines, [], "en", wrapped=True).skills

    assert [skill for skill in skills if "(" in skill] == []
    assert len(skills) == len({skill.casefold() for skill in skills})
    assert {"Python", "Testing"} <= set(skills)
    assert not {"advanced", "unit", "load"} & set(skills)


def test_levels_written_in_the_cv_win_over_the_model() -> None:
    levels = {language.code: language.level for language in draft().languages}
    assert levels == {"en": "c2", "de": "b2", "ig": "native"}


def test_words_that_are_not_in_the_cv_are_marked() -> None:
    result = draft(
        headline="Senior Data Wizard",
        experience=[entry("Data Engineer", "Stromwerke AG", start="2022-01", end="2031")],
    )

    assert result.unsure == ["headline"]
    job = result.items[0]
    assert job.unsure == ["organization", "end_date"]
    assert job.end_date is None  # 2031 is nowhere in the CV.


def test_odd_answers_do_no_harm() -> None:
    result = draft(
        full_name="  ",
        summary="21-900",
        experience=[
            entry(
                "Junior Data Engineer",
                "null",
                start="2021-12",
                end="2018-09",
                lines="x",
                points=["32", "0", "33-31", "1-38", "31", "999", "32"],
            ),
            entry("   "),
        ],
        languages=[{"code": "xx", "level": "c2"}, {"code": "NB", "level": "b1"}],
        skills=["", "SQL", "sql"],
    )

    assert result.full_name is None
    assert result.summary is None
    job = result.items[0]
    assert (job.start_date, job.end_date) == ("2018-09", "2021-12")
    assert job.organization is None
    assert job.lines == LineRange(first=31, last=32)  # From its points.
    assert job.highlights == [
        "Hamburg",
        "Ran the Airflow platform for 30 analysts and cut failed runs by 70%.",
    ]
    assert [language.code for language in result.languages] == ["no"]
    assert result.skills.count("SQL") == 1


def test_a_country_we_work_out_from_the_city_is_marked() -> None:
    result = draft(city="Hamburg", country=None)
    assert result.country == "Germany"
    result = draft(city="Lagos", country=None)
    assert result.country is None or "country" in result.unsure


def test_without_a_model_the_rules_read_what_they_can() -> None:
    word = extract(cv("word_tables.docx"))
    result = draft_from_rules(word.text.split("\n"), word.links, "en")

    assert (result.city, result.country) == ("Helsinki", "Finland")
    assert result.links == [
        "https://www.linkedin.com/in/maija-virtanen-example",
        "https://github.com/maija-example",
    ]
    assert {"Kotlin", "PostgreSQL", "Kubernetes"} <= set(result.skills)
    assert {spoken.code: spoken.level for spoken in result.languages} == {
        "fi": "native",
        "en": "c1",
        "sv": "b1",
    }
    assert result.items == []


def test_a_finnish_cv() -> None:
    finnish = extract(cv("finnish.docx"))
    lines = finnish.text.split("\n")
    language = cv_language(finnish.text)
    result = draft_from_rules(lines, finnish.links, language)

    assert language == "fi"
    assert result.full_name == "Eero Lahtinen"
    assert (result.city, result.country) == ("Oulu", "Finland")
    assert {"Power BI", "SQL", "Python", "Azure"} <= set(result.skills)
    assert [(spoken.code, spoken.level) for spoken in result.languages] == [
        ("fi", "native"),
        ("en", "c1"),
        ("sv", "a2"),
    ]


@pytest.mark.parametrize(
    ("lines", "expected"),
    [
        (["French (fluent, C1, DALF 2023), Greek (native)"], {"fr": "c1", "el": "native"}),
        (["Finnish", "Limited working proficiency"], {"fi": "b1"}),
        (["German: B1.2, Swedish: A1"], {"de": "b1", "sv": "a1"}),
        (["Fluent Finnish"], {"fi": "c1"}),
        (["Svenska: modersmål, engelska: flytande"], {"sv": "native", "en": "c1"}),
        (["Led expansion to the German market"], {}),
        (["English"], {}),
    ],
)
def test_reading_language_levels(lines: list[str], expected: dict[str, str]) -> None:
    assert {spoken.code: spoken.level for spoken in read_spoken_languages(lines)} == expected


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("12-14", (12, 14)),
        (" 7 ", (7, 7)),
        ("L3\u2013L5", (3, 5)),
        ("0-2", None),
        ("5-4", None),
        ("19-21", (19, 20)),
        ("19-90", None),
        ("21-22", None),
        ("1-20", None),
        ("", None),
        (None, None),
        ("twelve", None),
    ],
)
def test_line_ranges(value: str | None, expected: tuple[int, int] | None) -> None:
    assert parse_range(value, 20, 12) == expected


def test_copied_lines_become_one_paragraph() -> None:
    lines = ["\u2022 Built a cross-", "cultural team", "", "- with care"]
    assert copy_lines(lines, 1, 4) == "Built a cross-cultural team with care"
