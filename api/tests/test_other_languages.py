"""CVs and letters in Finnish, Swedish and German: what we put on them is in their language."""

import re
import uuid
from dataclasses import replace
from datetime import date
from io import BytesIO

import pytest
from docx import Document
from docx.oxml.ns import qn

from careerpilot.cv.document import compose, language_written
from careerpilot.cv.wording import WORDINGS, PaperLanguage, language_of
from careerpilot.db.models import Profile, ProfileItem, ProfileLanguage, ProfileSkill
from careerpilot.documents.draft import cv_language, draft_from_rules
from careerpilot.documents.extract import extract, read_pdf
from careerpilot.profile.store import ProfileParts
from careerpilot.reading.language_names import (
    LANGUAGE_NAMES,
    NAMES_IN_FINNISH,
    NAMES_IN_GERMAN,
    NAMES_IN_SWEDISH,
)
from careerpilot.reading.skills import catalog
from careerpilot.typeset.design import STYLES, Choices, StyleName
from careerpilot.typeset.fit import fit
from careerpilot.typeset.paper import CvPaper, LetterPaper, Paper, sender_of
from careerpilot.typeset.plain import as_text
from careerpilot.typeset.reading import read_back
from careerpilot.typeset.tex import as_tex
from careerpilot.typeset.word import as_word

TODAY = date(2026, 12, 24)
CLASSIC = STYLES["classic"]
ONE_LIST = replace(CLASSIC, skills_by_kind=False)
OTHERS: list[PaperLanguage] = ["fi", "sv", "de"]

PROFILE = Profile(
    user_id=uuid.uuid4(),
    full_name="Aino Lumme",
    email="aino@example.com",
    city="Tampere",
    country="Suomi",
    links=["https://code.example.com/aino"],
    headline="Backend-kehittäjä",
    summary="Rakennan palveluita, joihin ihmiset luottavat arjessaan. Olen työskennellyt kolme "
    "vuotta Pythonin ja PostgreSQL:n parissa.",
)
PARTS = ProfileParts(
    items=[
        ProfileItem(
            kind="experience",
            title="Backend-kehittäjä",
            organization="Saunavuoro Oy",
            location="Tampere",
            start_date="2024-08",
            is_current=True,
            highlights=[
                "Kehitin varausjärjestelmän, jota käyttää 40 000 asukasta",
                "Siirsin neljä palvelua Dockeriin ja lyhensin julkaisun 50 minuutista kahdeksaan",
            ],
        ),
        ProfileItem(
            kind="experience",
            title="Ohjelmistokehittäjä",
            organization="Kelopuu Health",
            location="Helsinki",
            start_date="2022-01",
            end_date="2024-05",
            highlights=["Toteutin ajanvarauksen rajapinnan ja testasin sen hoitajien kanssa"],
        ),
        ProfileItem(
            kind="education",
            title="Tietotekniikan kandidaatti",
            organization="Tampereen yliopisto",
            start_date="2018",
            end_date="2021",
            highlights=[],
        ),
        ProfileItem(
            kind="volunteering",
            title="Koodikerhon ohjaaja",
            organization="Tampereen koodikerho",
            start_date="2023-09",
            is_current=True,
            highlights=["Opetan Pythonia 10-vuotiaille joka toinen viikko"],
        ),
    ],
    skills=[
        ProfileSkill(name=name, slug=name.lower(), position=position)
        for position, name in enumerate(["Python", "FastAPI", "PostgreSQL", "Docker", "Scrum"])
    ],
    languages=[
        ProfileLanguage(code=code, level=level, position=position)
        for position, (code, level) in enumerate([("fi", "native"), ("en", "c1"), ("sv", "b1")])
    ],
)
CV = CvPaper(compose(PROFILE, PARTS, today=TODAY), sender_of(PROFILE))
LETTER = LetterPaper(
    text="Hei Kaarnaveneen väki,\n\nVeneenne tietävät jo, missä ne ovat, mutta ne eivät vielä "
    "kerro sitä muille. Rakensin saman puuttuvan osan saunavuoroille.\n\nYstävällisin "
    "terveisin,\nAino Lumme",
    sender=CV.sender,
    headline=CV.headline,
    job="Backend Developer",
    company="Kaarnavene Labs",
    place="Turku",
    on=TODAY,
    written="fi",
)


async def text_of(paper: Paper, style: StyleName = "classic") -> str:
    """Small capitals come out as capitals."""
    return re.sub(r"\s+", " ", extract((await fit(paper, STYLES[style])).printed.pdf).text)


# The words


@pytest.mark.parametrize("language", OTHERS)
def test_nothing_stays_in_english(language: PaperLanguage) -> None:
    words, english = WORDINGS[language], WORDINGS["en"]
    groups = {skill.group for skill in catalog().skills.values()} | {"Other", "Languages"}
    assert set(words.kinds) == groups
    assert set(words.headings) == set(english.headings)
    assert set(words.names) == set(LANGUAGE_NAMES)
    texts = [words.summary, words.skills, words.languages, *words.headings.values()]
    assert not {*texts} & {
        english.summary, english.skills, english.languages, *english.headings.values(),
    }  # fmt: skip


@pytest.mark.parametrize(
    ("language", "dates"),
    [
        ("en", ["Aug 2024 \u2013 Present", "Jan 2022 \u2013 May 2024", "2021", "Present"]),
        ("fi", ["8/2024 \u2013", "1/2022 \u2013 5/2024", "2021", "nykyinen"]),
        ("sv", ["8/2024 \u2013", "1/2022 \u2013 5/2024", "2021", "pågående"]),
        ("de", ["08/2024 \u2013 heute", "01/2022 \u2013 05/2024", "2021", "heute"]),
    ],
)
def test_dates(language: PaperLanguage, dates: list[str]) -> None:
    words = WORDINGS[language]
    assert dates == [
        words.dates("2024-08", None, True),
        words.dates("2022-01", "2024-05", False),
        words.dates("2021", "2021", False),
        words.dates(None, None, True),
    ]
    assert words.dates(None, None, False) == ""


def test_languages_people_speak() -> None:
    assert WORDINGS["fi"].language("fi", "native") == "suomi (äidinkieli)"
    assert WORDINGS["sv"].language("fi", "native") == "finska (modersmål)"
    assert WORDINGS["de"].language("en", "c1") == "Englisch (C1)"
    # They're written small in Finnish and Swedish, and never in German.
    assert all(name[0].islower() for name in NAMES_IN_FINNISH.values())
    assert all(name[0].islower() for name in NAMES_IN_SWEDISH.values())
    assert all(name[0].isupper() for name in NAMES_IN_GERMAN.values())


# Telling the language


@pytest.mark.parametrize(
    ("text", "language"),
    [
        ("Kehitin rajapinnan ja siirsin palvelut pilveen. Opetin myös uusia työntekijöitä.", "fi"),
        ("Jag byggde ett bokningssystem som används av 40 000 personer och ledde teamet.", "sv"),
        ("Entwicklung der Schnittstellen für ein Buchungssystem und Betreuung der Kunden.", "de"),
        ("Built the booking system that 40,000 people use, and led the team.", "en"),
        # Not one of ours, although Danish shares words with Swedish, and Estonian with Finnish.
        ("Jeg byggede et bookingsystem som bruges af 40.000 personer, og ledede teamet.", "en"),
        ("Arendasin broneerimissüsteemi, mida kasutab 40 000 inimest, ning juhtisin tiimi.", "en"),
        # Nothing to go by.
        ("", "en"),
        ("Python, FastAPI, PostgreSQL", "en"),
        # A few foreign names in an English text don't make it another language.
        ("Studied at Aalto-yliopisto and led the club Koodi ja kahvi in Espoo for a year.", "en"),
    ],
)
def test_the_language_of_a_text(text: str, language: PaperLanguage) -> None:
    assert language_of(text) == language


def test_the_language_of_a_cv() -> None:
    assert language_written(PROFILE, PARTS) == "fi" == CV.cv.language
    # Someone can want them in another one all the same.
    assert compose(PROFILE, PARTS, today=TODAY, language="sv").sections[0].heading == (
        "Arbetslivserfarenhet"
    )


# On paper


@pytest.mark.parametrize("style", STYLES)
async def test_a_finnish_cv(style: StyleName) -> None:
    printed = (await fit(CV, STYLES[style])).printed
    text = re.sub(r"\s+", " ", extract(printed.pdf).text)
    for heading in ("Profiili", "Taidot", "Työkokemus", "Koulutus"):
        assert heading.lower() in text.lower()
    assert "luottamustehtävät ja vapaaehtoistyö" in text.lower()
    assert "8/2024 \u2013" in text and "1/2022 \u2013 5/2024" in text and "2018 \u2013 2021" in text
    assert "suomi (äidinkieli), englanti (C1), ruotsi (B1)" in text.replace("Suomi", "suomi")
    assert not re.search(r"Present|Summary|Work experience|native|\bAug\b", text, re.IGNORECASE)
    # Everything is there for the software of an employer, too.
    assert all(part.found == part.of for part in read_back(printed.pdf, CV, STYLES[style]).parts)


@pytest.mark.parametrize("style", STYLES)
async def test_our_own_reader_understands_a_finnish_cv(style: StyleName) -> None:
    file = extract((await fit(CV, STYLES[style])).printed.pdf)
    language = cv_language(file.text)
    draft = draft_from_rules(file.text.split("\n"), file.links, language)
    assert language == "fi"
    assert (draft.full_name, draft.city) == ("Aino Lumme", "Tampere")
    assert {"Python", "FastAPI", "PostgreSQL", "Docker"} <= set(draft.skills)
    assert [(each.code, each.level) for each in draft.languages] == [
        ("fi", "native"), ("en", "c1"), ("sv", "b1"),
    ]  # fmt: skip


@pytest.mark.parametrize(
    ("language", "foot"), [("fi", "sivu 2/3"), ("sv", "sida 2 av 3"), ("de", "Seite 2 von 3")]
)
async def test_the_foot_of_a_later_page(language: PaperLanguage, foot: str) -> None:
    jobs, *others = CV.cv.sections
    many = replace(jobs, entries=jobs.entries * 15)
    long = replace(CV, cv=replace(CV.cv, sections=(many, *others)))
    design = replace(CLASSIC, language=language)
    printed = (await fit(long, design)).printed
    assert printed.pages == 3
    assert f"\nAino Lumme, {foot}\n" in read_pdf(printed.pdf).text
    # It isn't taken for a part of what stands there, and an upload comes without it.
    assert foot not in extract(printed.pdf).text
    assert all(part.found == part.of for part in read_back(printed.pdf, long, design).parts)


async def test_the_language_someone_chose() -> None:
    design = replace(CLASSIC, language="en")
    text = re.sub(r"\s+", " ", extract((await fit(CV, design)).printed.pdf).text)
    assert "Aug 2024 \u2013 Present" in text and "Finnish (native)" in text
    # What they wrote stays as it is, and most of the CV is still Finnish.
    assert "Kehitin varausjärjestelmän" in text
    assert "pdflang={fi-FI}" in as_tex(CV, design)


def test_long_words_leave_no_gaps() -> None:
    """Both edges of an English text can be straight. Finnish would have gaps between its words."""
    classic = Choices(style="classic")
    assert classic.design("en").justified and not classic.design("fi").justified
    assert Choices(justified=True).design("fi").justified
    english, finnish = (as_tex(CV, classic.design(language)) for language in ("en", "fi"))
    assert r"\AtBeginDocument{\cvfont{1}}" in english
    assert r"\AtBeginDocument{\cvfont{1}\cvragged}" in finnish


@pytest.mark.parametrize("style", STYLES)
async def test_a_finnish_letter(style: StyleName) -> None:
    text = await text_of(LETTER, style)
    assert "24.12.2026" in text
    assert "hakemus: backend developer" in text.lower()
    assert "Application for" not in text


def test_a_letter_goes_by_its_own_text() -> None:
    """Whatever the headings of the CV are in."""
    design = replace(CLASSIC, language="sv")
    assert r"\cvsection{Hakemus: Backend Developer}" in as_tex(LETTER, design)
    german = replace(LETTER, written="de")
    assert (german.subject, german.date) == ("Bewerbung als Backend Developer", "24. Dezember 2026")
    swedish = replace(LETTER, written="sv")
    assert (swedish.subject, swedish.date) == ("Ansökan: Backend Developer", "24 december 2026")
    assert LETTER.title == "Aino Lumme, hakemuskirje, Kaarnavene Labs"
    assert replace(LETTER, with_cv=True).title == "Aino Lumme, hakemus, Kaarnavene Labs"


def test_a_finnish_word_file() -> None:
    word = Document(BytesIO(as_word(CV, ONE_LIST)))
    headings = [each.text for each in word.paragraphs if each.style.name == "Heading 1"]  # type: ignore[union-attr]
    assert headings == [
        "Profiili", "Taidot", "Työkokemus", "Koulutus", "Luottamustehtävät ja vapaaehtoistyö",
        "Kielitaito",
    ]  # fmt: skip
    # So that Word doesn't underline every word of it.
    checks = {element.get(qn("w:val")) for element in word.styles.element.iter(qn("w:lang"))}
    assert checks == {"fi-FI"}


def test_finnish_as_plain_text() -> None:
    text = as_text(CV, ONE_LIST)
    assert "TYÖKOKEMUS\nBackend-kehittäjä" in text and "8/2024 \u2013" in text
    assert text.endswith("KIELITAITO\nSuomi (äidinkieli), englanti (C1), ruotsi (B1)")
    # By kind, they close the list of skills.
    names = ("Python", "Java", "FastAPI", "Docker")
    kinds = as_text(replace(CV, cv=replace(CV.cv, skills=names)), CLASSIC)
    assert (
        "TAIDOT\nOhjelmointi: Python, Java\nWeb ja mobiili: FastAPI\nPilvi ja DevOps: Docker\n"
        "Kielet: suomi (äidinkieli), englanti (C1), ruotsi (B1)\n"
    ) in kinds
