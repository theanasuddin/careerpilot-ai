"""What stands above the parts of a CV: finding it in one that somebody uploads, and putting it on
one of ours when it's not what we'd call them."""

from dataclasses import replace
from datetime import date
from io import BytesIO

import pytest
from docx import Document

from landswell.cv.wording import WORDINGS, Headed
from landswell.documents.extract import extract
from landswell.documents.headings import cv_language, headings_in, is_heading
from landswell.typeset.design import STYLES, StyleName
from landswell.typeset.example import example_cv
from landswell.typeset.fit import fit
from landswell.typeset.plain import as_text
from landswell.typeset.reading import is_odd, odd_headings, read_back
from landswell.typeset.word import as_word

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
    assert [heading for heading in ours if not is_heading(heading)] == []
    others = [
        "Certifications & Awards", "Professional experience", "Core competencies", "Key skills",
        "Employment history", "Selected projects", "Publications and talks", "Volunteer work",
        "Professional summary", "Licences and certifications", "Technical expertise",
        "Areas of expertise", "Side projects", "Professional development:", "Tekniset taidot",
        "Koulutustausta", "YRKESERFARENHET", "Kurser och certifieringar", "Beruflicher Werdegang",
        "EDV-KENNTNISSE", "Fähigkeiten und Kenntnisse",
    ]  # fmt: skip
    assert [heading for heading in others if not is_heading(heading)] == []
    # The end of a sentence can be on a line of its own.
    ends = [
        "core", "key", "relevant", "side projects", "tekniset taidot", "Kompetenzen", "Python",
        "Technical skills and more", "",
    ]  # fmt: skip
    assert [end for end in ends if is_heading(end)] == []


PARTS: tuple[Headed, ...] = tuple(WORDINGS["en"].headings)


def _uploaded(*lines: str) -> tuple[str, dict[Headed, str]]:
    return headings_in("\n".join(lines), PARTS)


def test_what_an_uploaded_cv_says() -> None:
    assert _uploaded(
        "MIRA LIND", "PROFESSIONAL SUMMARY", "I build web apps.", "WORK HISTORY", "Saunavuoro Oy",
        "IT SKILLS:", "Python, SQL", "EDUCATION", "CERTIFICATES & COURSES",
    ) == ("en", {
        "summary": "Professional summary", "experience": "Work history", "skills": "IT skills",
        "certificate": "Certificates & courses",
    })  # fmt: skip
    # Theirs have capitals of their own. Next to another heading, that counts as well.
    assert _uploaded("About Me", "Work Experience", "Education", "Volunteer Work")[1] == {
        "summary": "About Me",
        "experience": "Work Experience",
        "volunteering": "Volunteer Work",
    }
    assert _uploaded("Work Experience", "Education", "Skills")[1] == {}


def test_what_an_uploaded_cv_doesnt_say() -> None:
    # Ours has one place for all the jobs, and one for all the skills.
    two = ("Relevant experience", "Other experience", "Technical skills", "Soft skills")
    assert _uploaded(*two, "Selected projects")[1] == {"project": "Selected projects"}
    # The same one again on the next page is still the same.
    assert _uploaded("Work history", "Education", "WORK HISTORY")[1] == {
        "experience": "Work history"
    }
    # In a sentence, or beside something else, it's no heading.
    assert _uploaded("I have technical skills", "Technical skills: Python", "Education")[1] == {}
    assert headings_in("Work history\nCore skills", ["skills"])[1] == {"skills": "Core skills"}


def test_what_an_uploaded_cv_says_in_other_languages() -> None:
    assert _uploaded("Työhistoria", "Osaaminen", "Koulutus", "Kielet") == (
        "fi",
        {"experience": "Työhistoria", "skills": "Osaaminen", "languages": "Kielet"},
    )
    assert _uploaded("YRKESERFARENHET", "Utbildning", "Profil", "Språk") == (
        "sv",
        {"experience": "Yrkeserfarenhet", "languages": "Språk"},
    )
    # Every noun has a capital there.
    assert _uploaded("ÜBER MICH", "BERUFLICHER WERDEGANG", "KENNTNISSE UND FÄHIGKEITEN") == (
        "de",
        {
            "summary": "Über mich",
            "experience": "Beruflicher Werdegang",
            "skills": "Kenntnisse und Fähigkeiten",
        },
    )


def test_headings_tell_the_language() -> None:
    assert cv_language("Mira Lind\nTechnical skills\nPython\nWork history") == "en"
    assert cv_language("Aino Lumme\nTYÖKOKEMUS:\nKoulutus") == "fi"
    # In both of these, that's what it says.
    assert cv_language("Profil\nProjekt") is None


def test_what_software_knows_of_them() -> None:
    known = [
        "About", "Papers", "Professional development", "Technical proficiencies", "Voluntary work",
        "Sertifioinnit", "Om mig", "Ideellt arbete", "Berufliche Laufbahn", "Zu meiner Person",
    ]  # fmt: skip
    assert list(filter(is_odd, known)) == []
    assert all(map(is_odd, ("Tech stack", "Open source", "What I'm about", "Minusta")))


def test_another_language_has_none_of_it() -> None:
    design = replace(STYLES["classic"], called={"en": CALLED}, language="fi")
    text = as_text(CV, design)
    assert "TYÖKOKEMUS" in text and "PROFIILI" in text and "EXPERIENCE" not in text
