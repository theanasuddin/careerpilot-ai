"""Interests, references and whatever else has a heading of its own: finding it in a CV that someone
uploads, and setting it on ours."""

import re
from collections.abc import Sequence
from dataclasses import replace
from datetime import date
from io import BytesIO

import pytest
from docx import Document

from careerpilot.cv.changes import key_of_own
from careerpilot.cv.document import CvOwnSection, in_language
from careerpilot.cv.wording import WORDINGS, PaperLanguage, own_kind
from careerpilot.documents.draft import DraftOwnSection
from careerpilot.documents.extract import extract
from careerpilot.documents.own_sections import find_own_sections, without_own_sections
from careerpilot.typeset.design import PARTS, STYLES, Part, StyleName
from careerpilot.typeset.example import example_cv
from careerpilot.typeset.fit import fit
from careerpilot.typeset.paper import CvPaper
from careerpilot.typeset.plain import as_text
from careerpilot.typeset.reading import read_back
from careerpilot.typeset.tex import as_tex
from careerpilot.typeset.word import as_word

RADIOS = "Cross-country skiing, choir singing, and old radios that need fixing"
ANNA = "Anna Virtanen, Engineering Manager, Kuura Oy, anna.virtanen@kuura.example, +358 40 123 4567"
PEKKA = "Pekka Korhonen, Senior Lecturer, Tampere University, pekka@korhonen.example"


# In a CV that someone uploads


def found(text: str, *, wrapped: bool = True) -> list[DraftOwnSection]:
    return find_own_sections(text.split("\n"), wrapped=wrapped)


def said(text: str, *, wrapped: bool = True) -> dict[str, list[str]]:
    return {each.heading: each.lines for each in found(text, wrapped=wrapped)}


def test_a_usual_cv() -> None:
    text = """\
Mira Lind
Backend developer
Work experience
Developer, Kuura Oy
2019 - 2021
Built the page where people book a sauna.
Languages
Finnish (native), English (C1)
Interests
Cross-country skiing, choir singing, and old radios that
need fixing
References
Anna Virtanen, Engineering Manager, Kuura Oy
anna.virtanen@kuura.example, +358 40 123 4567
Pekka Korhonen, Senior Lecturer, Tampere University
pekka@korhonen.example"""
    interests, references = found(text)
    assert (interests.heading, interests.lines) == ("Interests", [RADIOS])
    assert (references.heading, references.lines) == ("References", [ANNA, PEKKA])
    assert [(each.spot.first, each.spot.last) for each in (interests, references)] == [
        (9, 11),
        (12, 16),
    ]
    # That's all a model gets to see, and what it says about line 6 is still about line 6.
    left = without_own_sections(text.split("\n"), [interests, references])
    assert left == [*text.split("\n")[:8], *[""] * 8]


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        pytest.param(
            "HARRASTUKSET\n\u2022 Kuntosali\n\u2022 Shakki\n\u2022 Kuorolaulu\nKOULUTUS",
            {"Harrastukset": ["Kuntosali, Shakki, Kuorolaulu"]},
            id="a word in each line",
        ),
        pytest.param(
            "Interests\nchess\nbaking\nlong walks\nEducation",
            {"Interests": ["Chess, baking, long walks"]},
            id="in small letters",
        ),
        pytest.param(
            "Interests\nCross-country skiing,\nchoir singing, old\nradios and long\nwalks with\n"
            "my dog\nSkills",
            {
                "Interests": [
                    "Cross-country skiing, choir singing, old radios and long walks with my dog"
                ]
            },
            id="in a narrow column",
        ),
        pytest.param(
            "Hobbies: chess, baking and\nlong walks\nDriving licence: B\nReferences: on request",
            {
                "Hobbies": ["Chess, baking and long walks"],
                "Driving licence": ["B"],
                "References": ["On request"],
            },
            id="beside its heading",
        ),
        pytest.param(
            "Suosittelijat\nAnna Virtanen\nKehityspäällikkö, Kuura Oy\nPuh. 040 123 4567\n"
            "anna@kuura.example\n\nPekka Korhonen\nLehtori\npekka@korhonen.example",
            {
                "Suosittelijat": [
                    "Anna Virtanen, Kehityspäällikkö, Kuura Oy, Puh. 040 123 4567, "
                    "anna@kuura.example",
                    "Pekka Korhonen, Lehtori, pekka@korhonen.example",
                ]
            },
            id="a line for each thing about a person",
        ),
        pytest.param(
            f"Referees\n\u2022 {ANNA}\n\u2022 {PEKKA}",
            {"Referees": [ANNA, PEKKA]},
            id="people with bullets",
        ),
        pytest.param(
            "Asevelvollisuus\nPorin prikaati, 1/2015 - 12/2015, alikersantti\nKielitaito\nSuomi",
            {"Asevelvollisuus": ["Porin prikaati, 1/2015 - 12/2015, alikersantti"]},
            id="military service with its dates",
        ),
        pytest.param(
            "Hobbies\nI've run a marathon every year since 2015 and coached a youth team in 2019.\n"
            "Education",
            {
                "Hobbies": [
                    "I've run a marathon every year since 2015 and coached a youth team in 2019."
                ]
            },
            id="a year in a sentence",
        ),
        pytest.param(
            "Fritid\nJag spelar innebandy och är ledare för ett barnlag i Esbo.\nReferenser\n"
            "Lämnas på begäran.",
            {
                "Fritid": ["Jag spelar innebandy och är ledare för ett barnlag i Esbo."],
                "Referenser": ["Lämnas på begäran."],
            },
            id="Swedish",
        ),
        pytest.param(
            "References\nAnna Virtanen\nEngineering Manager, Kuura Oy\nLudwig van der Berg\n"
            "Lecturer, Tampere University",
            {
                "References": [
                    "Anna Virtanen",
                    "Engineering Manager, Kuura Oy",
                    "Ludwig van der Berg",
                    "Lecturer, Tampere University",
                ]
            },
            id="people without a way to reach them",
        ),
        pytest.param(
            "INTERESTS\nPhotography\nHiking\nMY TOOLBOX\nFigma",
            {"Interests": ["Photography, Hiking"]},
            id="a heading we don't know, in capitals",
        ),
        pytest.param(
            "Interests\nPhotography\nMy toolbox:\nFigma",
            {"Interests": ["Photography"]},
            id="a heading we don't know, with a colon",
        ),
        # These aren't what they look like.
        pytest.param(
            "Referenzen\nMigration der Datenplattform, Stromwerk GmbH", {}, id="projects in German"
        ),
        pytest.param("References\nKuura Oy, their first data platform", {}, id="a customer"),
        pytest.param(
            "Interests\nData\nEngineer, Stromwerk GmbH\nJan 2022 - Present\nBuilt a lakehouse",
            {},
            id="a job below it",
        ),
        pytest.param("Interests\nEducation\nMSc, Tampere University", {}, id="nothing below it"),
        pytest.param(
            "Interests in data and people led me here.\nBuilt a lakehouse.", {}, id="a sentence"
        ),
    ],
)
def test_other_layouts(text: str, expected: dict[str, list[str]]) -> None:
    assert said(text) == expected


def test_a_word_file_breaks_no_lines() -> None:
    """Every line is a paragraph there, however long the one before it is."""
    long = "I sing in a choir that travels to a small town somewhere in Finland every summer"
    text = f"Interests\n{long}\nBaking, mostly bread from a sourdough that is older than my career"
    assert len(said(text, wrapped=False)["Interests"]) == 2


# On ours


def with_own(*sections: tuple[str, Sequence[str]], language: PaperLanguage = "en") -> CvPaper:
    paper = example_cv(date(2026, 12, 24))
    own = tuple(CvOwnSection(key_of_own(name), name, name, tuple(of)) for name, of in sections)
    return replace(paper, cv=in_language(replace(paper.cv, own_sections=own), language))


CV = with_own(("Interests", [RADIOS]), ("References", [ANNA, PEKKA]))


@pytest.mark.parametrize("style", STYLES)
async def test_software_finds_them_and_so_do_we(style: StyleName) -> None:
    design = STYLES[style]
    fitted = await fit(CV, design)
    assert fitted.printed.pages == 1
    read = read_back(fitted.printed.pdf, CV, design)
    assert [(part.part, part.found, part.of) for part in read.parts][-1] == ("own", 3, 3)
    # Someone may upload the CV they made here.
    text = extract(fitted.printed.pdf).text
    assert [lines for lines in said(text).values()] == [[RADIOS], [ANNA, PEKKA]]


def test_one_text_is_a_paragraph_and_several_are_a_list() -> None:
    tex = as_tex(CV, STYLES["classic"])
    assert rf"\cvtext{{{RADIOS.replace('need fixing', 'need~fixing')}}}" in tex.replace(
        "\u00a0", "~"
    )
    assert tex.count(r"\cvitem{") == 2

    word = Document(BytesIO(as_word(CV, STYLES["classic"])))
    *_, first, radios, second, anna, pekka = word.paragraphs
    assert (first.text, radios.text, second.text) == ("Interests", RADIOS, "References")
    assert (anna.text, pekka.text) == (ANNA, PEKKA)
    assert (anna.paragraph_format.first_line_indent or 0) < 0

    assert as_text(CV, STYLES["classic"]).endswith(
        f"INTERESTS\n{RADIOS}\n\nREFERENCES\n{ANNA}\n{PEKKA}"
    )


async def test_they_go_where_they_are_wanted() -> None:
    order: tuple[Part, ...] = ("own", *(part for part in PARTS if part != "own"))
    design = replace(STYLES["plain"], order=order, headings="written")
    printed = (await fit(CV, design)).printed
    text = extract(printed.pdf).text
    assert text.index("Interests") < text.index("References") < text.index("Work experience")
    assert [part.part for part in read_back(printed.pdf, CV, design).parts][:4] == [
        "contact", "summary", "own", "skills",
    ]  # fmt: skip


# Their headings


@pytest.mark.parametrize(
    ("typed", "headings"),
    [
        ("Interests", ["Interests", "Harrastukset", "Intressen", "Interessen"]),
        ("Hobbies & interests", ["Hobbies & interests", "Harrastukset", "Intressen", "Interessen"]),
        ("REFERENCES", ["REFERENCES", "Suosittelijat", "Referenser", "Referenzen"]),
        ("Varusmiespalvelus", ["Military service", "Varusmiespalvelus", "Värnplikt", "Wehrdienst"]),
        ("Körkort", ["Driving licence", "Ajokortti", "Körkort", "Führerschein"]),
        ("Patents", ["Patents"] * 4),
    ],
)
def test_a_heading_we_know_follows_the_language_of_the_others(
    typed: str, headings: list[str]
) -> None:
    languages: list[PaperLanguage] = ["en", "fi", "sv", "de"]
    paper = [with_own((typed, ["Text"]), language=language) for language in languages]
    assert [cv.cv.own_sections[0].heading for cv in paper] == headings
    # What it says on the profile, and with it the key, stays.
    assert {cv.cv.own_sections[0].typed for cv in paper} == {typed}


def test_no_heading_means_two_things() -> None:
    names = [
        (name.casefold(), kind)
        for words in WORDINGS.values()
        for kind, known in words.own.items()
        for name in known
    ]
    assert len(dict(names)) == len(set(names))
    assert all(own_kind(name) == kind for name, kind in names)
    # Ours fit on the profile's form, and none of them is a heading of another part.
    others = {
        heading.casefold() for words in WORDINGS.values() for heading in words.headings.values()
    }
    assert not others & {name for name, _ in names}
    assert max(len(name) for name, _ in names) <= 60


def test_customers_are_no_references() -> None:
    """Consultants in Finland list their customers' projects under this heading."""
    assert own_kind("Referenssit") is None
    assert re.sub(r"\W", "", str(own_kind(" References: "))) == "references"
