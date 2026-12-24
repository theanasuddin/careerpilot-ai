"""What's in the text of our PDFs, and CVs as plain text for forms."""

import re
from dataclasses import replace
from datetime import date

import pytest

from careerpilot.cv.document import CvText
from careerpilot.typeset.design import STYLES, StyleName
from careerpilot.typeset.engine import run
from careerpilot.typeset.example import example_cv, example_letter
from careerpilot.typeset.fit import STEPS, fit
from careerpilot.typeset.paper import CvPaper, Paper
from careerpilot.typeset.plain import as_text
from careerpilot.typeset.reading import Found, ReadPart, read_back
from careerpilot.typeset.tex import as_tex

CLASSIC = STYLES["classic"]
CV, LETTER = example_cv(date(2026, 12, 24)), example_letter(date(2026, 12, 24))
JOBS, PROJECTS, STUDIES = CV.cv.sections


def told(paper: Paper, pdf: bytes, style: StyleName = "classic") -> dict[ReadPart, tuple[int, int]]:
    parts = read_back(pdf, paper, STYLES[style]).parts
    return {part.part: (part.found, part.of) for part in parts}


@pytest.mark.parametrize("style", STYLES)
async def test_software_finds_all_of_it(style: StyleName) -> None:
    everything = {
        # A name, a headline, a town, an address for emails and two links.
        "contact": (6, 6),
        "summary": (1, 1),
        "skills": (12, 12),
        "experience": (2, 2),
        "project": (1, 1),
        "education": (2, 2),
        "languages": (2, 2),
    }
    # Set very close, the dates come after everything else about a project.
    for squeeze in (STEPS[0], STEPS[-1]):
        printed = await run(as_tex(CV, STYLES[style], squeeze))
        assert told(CV, printed.pdf, style) == everything
    letter = await fit(LETTER, STYLES[style])
    assert told(LETTER, letter.printed.pdf, style) == {"contact": (6, 6), "letter": (6, 6)}


async def test_a_page_that_ends_in_the_middle_of_a_sentence() -> None:
    point = CvText(" and ".join(f"built part {part} of it" for part in range(600)))
    jobs = replace(JOBS, entries=(replace(JOBS.entries[0], lines=(point,)),))
    long = replace(CV, cv=replace(CV.cv, sections=(jobs,)))
    printed = (await fit(long, CLASSIC)).printed
    text = read_back(printed.pdf, long, CLASSIC).text
    assert re.search(r"of it.*\nMira Lind, page 2 of 3\n.*built part", text)
    assert told(long, printed.pdf)["experience"] == (1, 1)


async def test_what_is_missing() -> None:
    pdf = (await fit(CV, CLASSIC)).printed.pdf

    def with_job(**changes: object) -> CvPaper:
        first, second = JOBS.entries
        jobs = replace(JOBS, entries=(replace(first, **changes), second))
        return replace(CV, cv=replace(CV.cv, sections=(jobs, PROJECTS, STUDIES)))

    assert told(with_job(), pdf)["experience"] == (2, 2)
    # The dates of another job don't count for this one.
    assert told(with_job(dates=JOBS.entries[1].dates), pdf)["experience"] == (1, 2)
    points = (*JOBS.entries[0].lines, CvText("Answered the phone."))
    assert told(with_job(lines=points), pdf)["experience"] == (1, 2)

    # C isn't there just because Docker is, and neither is Java because of JavaScript.
    skills = replace(CV, cv=replace(CV.cv, skills=("C", "Java", "Script", "Python")))
    assert told(skills, pdf)["skills"] == (2, 4)
    sender = replace(CV.sender, phone="+358 40 555 0100")
    assert told(replace(CV, sender=sender), pdf)["contact"] == (6, 7)


async def test_skills_that_someone_leaves_out_are_not_missing() -> None:
    few = replace(CLASSIC, most_skills=10)
    parts = read_back((await fit(CV, few)).printed.pdf, CV, few).parts
    assert Found("skills", 10, 10) in parts


async def test_skills_that_are_mostly_signs() -> None:
    signs = ("C++", "C#", ".NET", "Node.js", "CI/CD", "R&D", "F#")
    paper = replace(CV, cv=replace(CV.cv, skills=signs))
    for style in STYLES:
        printed = (await fit(paper, STYLES[style])).printed
        assert told(paper, printed.pdf, style)["skills"] == (len(signs), len(signs))


def test_a_cv_as_plain_text() -> None:
    sender = replace(CV.sender, phone="+358 40 555 0100")
    short = replace(CV.cv, sections=(replace(JOBS, entries=JOBS.entries[1:]), STUDIES))
    assert (
        as_text(CvPaper(short, sender), CLASSIC)
        == """\
Mira Lind
Backend developer
Tampere, Finland | +358 40 555 0100 | mira@example.com
https://mira.example.com
https://code.example.com/mira

SUMMARY
I build backend services in Python and PostgreSQL, and I like the part where a slow page \
gets fast. I've written enough React to finish a feature on my own. My Finnish gets me through \
a lunch table, and I'm taking a course to get it through a meeting.

SKILLS
Programming: Python, SQL, Java, TypeScript
Web and mobile: FastAPI, React, REST APIs
Databases: PostgreSQL
Cloud and DevOps: Docker, Git, GitHub Actions, Linux
Languages: English (C1), Finnish (A2)

WORK EXPERIENCE
Teaching Assistant, Tampere University, Tampere (Sep 2023 \u2013 May 2024)
- Helped 80 students with their first Java course.
- Wrote the exercises for its weeks on recursion and testing.

EDUCATION
MSc Computer Science, Tampere University (2022 \u2013 2024)
- Thesis on finding errors in sensor data with Python.

BSc Computer Science, University of Tartu (2019 \u2013 2022)"""
    )

    # The parts have the order that someone chose, and whatever isn't there leaves no gap.
    design = replace(CLASSIC, skills_by_kind=False, order=("languages", "skills"))
    bare = replace(CV.cv, summary=CvText(""), sections=())
    text = as_text(CvPaper(bare, replace(CV.sender, place="", links=())), design)
    assert text.startswith(
        "Mira Lind\nBackend developer\nmira@example.com\n\nLANGUAGES\nEnglish (C1)"
    )
    assert "\n\nSKILLS\nPython, FastAPI, PostgreSQL, " in text


def test_a_letter_as_plain_text() -> None:
    assert as_text(LETTER, CLASSIC) == LETTER.text
