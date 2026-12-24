"""What stands above the parts of a CV, when it's not what we'd call them."""

from dataclasses import replace
from datetime import date
from io import BytesIO

import pytest
from docx import Document

from careerpilot.cv.wording import WORDINGS, Headed
from careerpilot.documents.extract import extract
from careerpilot.documents.points import HEADING
from careerpilot.typeset.design import STYLES, StyleName
from careerpilot.typeset.example import example_cv
from careerpilot.typeset.fit import fit
from careerpilot.typeset.plain import as_text
from careerpilot.typeset.reading import odd_headings, read_back
from careerpilot.typeset.word import as_word

CV = example_cv(date(2026, 12, 24))
# As long as they get, and with signs that mean something to LaTeX.
LONGEST = "Projects & other things I do at 100% #fun"[:40]
CALLED: dict[Headed, str] = {
    "summary": "About me",
    "experience": "Experience",
    "project": LONGEST,
    "skills": "What I bring",
}


@pytest.mark.parametrize("style", STYLES)
async def test_every_file_says_it(style: StyleName) -> None:
    design = replace(STYLES[style], called={"en": CALLED}, headings="written")
    pdf = (await fit(CV, design)).printed.pdf
    on_paper = extract(pdf).text.split("\n")
    in_word = [each.text for each in Document(BytesIO(as_word(CV, design))).paragraphs]
    as_plain = as_text(CV, design).split("\n")
    for heading in CALLED.values():
        assert heading in on_paper and heading in in_word and heading.upper() in as_plain
    for usual in ("Summary", "Work experience", "Projects", "Skills"):
        assert usual not in on_paper and usual not in in_word
    # The others keep theirs, and everything still comes through.
    assert "Education" in on_paper
    assert all(part.found == part.of for part in read_back(pdf, CV, design).parts)


def _odd(*headings: str) -> list[str]:
    """Those that software may not know, when a part of a CV is called that."""
    designs = [replace(STYLES["classic"], called={"en": {"skills": each}}) for each in headings]
    return [heading for design in designs for heading in odd_headings(CV.cv, design)]


def test_what_software_may_not_know() -> None:
    odd = ["What I bring", "Toolbox", "Where I've been", "Key facts", "Things I like", "\u2605"]
    assert _odd(*odd) == odd
    usual = [
        "Certifications & Awards", "Professional experience", "Personal projects", "Key skills",
        "Career highlights", "Research interests", "Publications and talks", "Tools", LONGEST,
        "Osaaminen ja työkalut", "Harrasteprojektit", "Koulutustausta", "Yrkeserfarenhet",
        "Språk", "Projekterfahrung", "Beruflicher Werdegang", "Über mich",
    ]  # fmt: skip
    assert _odd(*usual) == []


def test_ours_are_the_usual_ones() -> None:
    ours = [heading for words in WORDINGS.values() for heading in words.headings.values()]
    assert _odd(*ours) == []
    # Our own reader knows where these begin in a CV that somebody uploads.
    assert [heading for heading in ours if not HEADING.fullmatch(heading)] == []
    others = [
        "Certifications & Awards", "Professional experience", "Core competencies", "Key skills",
        "Employment history", "Selected projects", "Publications and talks", "Volunteer work",
        "Professional summary", "Licences and certifications", "Technical expertise",
    ]  # fmt: skip
    assert [heading for heading in others if not HEADING.fullmatch(heading)] == []
    # The last word of a sentence can be on a line of its own.
    assert [each for each in ("core", "key", "relevant") if HEADING.fullmatch(each)] == []


def test_another_language_has_none_of_it() -> None:
    design = replace(STYLES["classic"], called={"en": CALLED}, language="fi")
    text = as_text(CV, design)
    assert "TYÖKOKEMUS" in text and "PROFIILI" in text and "EXPERIENCE" not in text
