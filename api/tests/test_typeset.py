"""CVs and letters on paper: what LaTeX makes of someone's words, choices and pages."""

import asyncio
import re
from dataclasses import replace
from datetime import date
from io import BytesIO
from typing import Any

import pytest
from docx import Document
from docx.enum.text import WD_PARAGRAPH_ALIGNMENT
from pydantic import ValidationError

from careerpilot.cv.document import CvText
from careerpilot.documents.draft import draft_from_rules
from careerpilot.documents.extract import extract
from careerpilot.typeset import engine
from careerpilot.typeset.design import (
    COLOURS,
    PARTS,
    STYLES,
    TYPEFACES,
    Choices,
    Design,
    Part,
    StyleName,
    TypefaceName,
)
from careerpilot.typeset.engine import FOLDER
from careerpilot.typeset.example import example_cv, example_letter
from careerpilot.typeset.fit import fit
from careerpilot.typeset.pages import WIDTH, pictures
from careerpilot.typeset.paper import CvPaper, LetterPaper, Paper
from careerpilot.typeset.tex import HEAD, as_tex, left_out
from careerpilot.typeset.word import as_word
from careerpilot.typeset.words import EVERY_SIGN, latex, unprintable

TODAY = date(2026, 12, 24)
# These may come back as another sign that says the same: quotation marks, hyphens, small
# numbers, the Greek letter in "microseconds", and letters that two alphabets share.
ALIKE = "\"'\u02bc\u2010\u2011\u2012\u00b9\u00b2\u00b3\u00b5\u03bc\u0132\u0133\u0162"
CV, LETTER = example_cv(TODAY), example_letter(TODAY)


def says(text: str, paper: LetterPaper = LETTER) -> LetterPaper:
    return replace(paper, text=text)


def longer(times: int) -> CvPaper:
    """The same CV with more jobs on it. Three times make a page and a few lines, five make a page
    and a half."""
    jobs, *others = CV.cv.sections
    more = replace(jobs, entries=jobs.entries * times)
    return replace(CV, cv=replace(CV.cv, sections=(more, *others)))


async def text_of(paper: Paper, design: Design = STYLES["classic"]) -> str:
    return read((await fit(paper, design)).printed.pdf)


def read(pdf: bytes) -> str:
    """As our own CV reader finds it, which isn't the kindest."""
    return re.sub(r"\s+", " ", extract(pdf).text)


@pytest.mark.parametrize("style", STYLES)
async def test_every_style_keeps_every_word(style: StyleName) -> None:
    found = await fit(CV, STYLES[style])
    assert (found.printed.pages, found.tighter, found.fits) == (1, False, True)
    file = extract(found.printed.pdf)
    text = re.sub(r"\s+", " ", file.text)
    for section in CV.cv.sections:
        for entry in section.entries:
            for part in (entry.title, entry.organization, entry.location, entry.when):
                assert part in text
            for line in entry.lines:
                assert line.text.replace("'", "\u2019") in text
    assert CV.cv.summary.text.replace("'", "\u2019") in text
    for skill in CV.cv.skills:
        assert skill in text
    assert {link.url for link in file.links} >= {"mailto:mira@example.com", *CV.sender.links}


@pytest.mark.parametrize("style", STYLES)
async def test_our_own_reader_understands_it(style: StyleName) -> None:
    file = extract((await fit(CV, STYLES[style])).printed.pdf)
    draft = draft_from_rules(file.text.split("\n"), file.links, "en")
    assert (draft.full_name, draft.city) == ("Mira Lind", "Tampere")
    assert set(CV.cv.skills) <= set(draft.skills)
    assert [(each.code, each.level) for each in draft.languages] == [("en", "c1"), ("fi", "a2")]


@pytest.mark.parametrize("typeface", TYPEFACES)
async def test_every_typeface_has_every_sign(typeface: TypefaceName) -> None:
    # The last ones aren't in any of them, and are put together from a letter and its accent.
    signs = f"{EVERY_SIGN}\u0101\u0137\u015d\u0177\u021b\u1e83\u1ebf\u1ef9"
    design = replace(STYLES["classic"], typeface=typeface)
    tex = as_tex(says(" ".join(signs)), design)
    # LaTeX stops when a typeface doesn't have one.
    strict = tex.replace(r"\begin{document}", r"\tracinglostchars=3 \begin{document}")
    text = read((await engine.run(strict)).pdf)
    for sign in signs:
        assert sign in text or sign in ALIKE


def test_the_folder_was_made_for_this_head() -> None:
    """Otherwise the packages in it aren't those that the documents ask for."""
    assert (FOLDER / "careerpilot.ini").read_text() == f"{HEAD}\\dump\n"


async def test_nothing_someone_writes_is_a_command() -> None:
    nasty = [
        r"\input{/etc/passwd}", r"\write18{ls}", r"\end{document}", r"\def\x{y}", "$x^2$ & #1",
        "100% {of} it_ ~ ^^5c", r"C:\new\text", "``quoted'' <<so>> --- a -- b ,, `x`", "\\\\[9cm]",
    ]  # fmt: skip
    text = await text_of(says("Dear all,\n\n" + "\n\n".join(nasty) + "\n\nBye,\nMira"))
    for line in nasty[:-2]:
        assert line in text
    assert r"\\[9cm]" in text and "root:" not in text
    assert "--- a -- b ,, `x`" in text


async def test_words_that_need_care() -> None:
    said = 'I\'d say "yes" to C++, C#, .NET, R&D and 2,400 \u20ac/month at 100%.'
    sender = replace(LETTER.sender, name="Zo\u00eb \u0141ukasz O'Neil-\u015awi\u0119cka")
    text = await text_of(says(said, replace(LETTER, sender=sender)))
    assert "Zo\u00eb \u0141ukasz O\u2019Neil-\u015awi\u0119cka" in text
    assert (
        "I\u2019d say \u201cyes\u201d to C++, C#, .NET, R&D and 2,400 \u20ac/month at 100%." in text
    )


def test_characters_no_typeface_has() -> None:
    assert unprintable("Caf\u00e9, \u0106iri\u0107, 5 \u2264 6") == []
    assert unprintable("Hi \U0001f600 \u4f60\u597d \u4f60") == ["\U0001f600", "\u4f60", "\u597d"]
    assert latex("Hi \U0001f600!") == "Hi !"
    assert left_out(says("Thanks \U0001f64f")) == ["\U0001f64f"]
    assert left_out(CV) == left_out(LETTER) == []


# What people choose


def test_choices_stay_when_the_style_changes() -> None:
    chosen = Choices(style="pilot", typeface="charter", size=2)
    assert chosen.design() == replace(STYLES["pilot"], typeface="charter", size=2)
    assert chosen.model_copy(update={"style": "plain"}).design() == replace(
        STYLES["plain"], typeface="charter", size=2
    )
    assert Choices().design() == STYLES["classic"]


@pytest.mark.parametrize(
    "wrong",
    [
        {"style": "fancy"},
        {"typeface": "comic_sans"},
        {"colour": "#ff0000"},
        {"size": 9},
        {"order": ["skills"]},
        {"order": [*PARTS[:-1], "skills"]},
    ],
)
def test_choices_that_do_not_exist(wrong: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        Choices(**wrong)


def test_every_colour_is_easy_to_read() -> None:
    for colour in COLOURS.values():
        red, green, blue = (int(colour[at : at + 2], 16) / 255 for at in (0, 2, 4))
        light = [
            part / 12.92 if part <= 0.04045 else ((part + 0.055) / 1.055) ** 2.4
            for part in (red, green, blue)
        ]
        shine = 0.2126 * light[0] + 0.7152 * light[1] + 0.0722 * light[2]
        assert 1.05 / (shine + 0.05) >= 4.5


async def test_the_parts_go_where_they_are_wanted() -> None:
    order: tuple[Part, ...] = (
        "education", "languages", "project", "experience", "skills", "certificate",
        "publication", "volunteering",
    )  # fmt: skip
    apart = replace(STYLES["plain"], order=order, skills_by_kind=False, headings="written")
    text = await text_of(CV, apart)
    places = [
        text.index(heading)
        for heading in (
            "Summary",
            "Education",
            "Languages",
            "Projects",
            "Work experience",
            "Skills",
        )
    ]
    assert places == sorted(places)
    assert "Skills Python, FastAPI, PostgreSQL" in text and "English (C1), Finnish (A2)" in text
    # The languages people speak are among their skills when those stand by kind.
    together = await text_of(CV, replace(apart, skills_by_kind=True))
    assert "Languages: English (C1), Finnish (A2)" in together
    assert "Programming: Python, SQL, Java, TypeScript" in together


async def test_kinds_with_one_skill_share_a_line() -> None:
    few = replace(CV.cv, skills=("Python", "PostgreSQL", "Docker", "Scrum", "Origami"))
    text = await text_of(replace(CV, cv=few))
    assert "Other: Python, PostgreSQL, Docker, Scrum, Origami" in text


async def test_a_cv_with_next_to_nothing_on_it() -> None:
    empty = replace(
        CV.cv, headline=CvText(""), summary=CvText(""), skills=(), sections=(), languages=()
    )
    sender = replace(CV.sender, name="", place="", links=())
    for design in STYLES.values():
        printed = (await fit(CvPaper(empty, sender), design)).printed
        assert printed.pages == 1 and printed.last_page < 0.2


# Pages


async def test_a_few_lines_do_not_get_a_page_of_their_own() -> None:
    roomy = replace(STYLES["timeline"], size=4)
    found = await fit(CV, roomy)
    assert (found.printed.pages, found.tighter, found.fits) == (1, True, True)
    # Only the space is less. The text is as large as they wanted it.
    assert found.squeeze.size == 0


async def test_one_page_when_they_ask_for_it() -> None:
    long = longer(3)
    assert (await fit(long, STYLES["classic"])).printed.pages == 2
    one = await fit(long, replace(STYLES["classic"], one_page=True))
    assert (one.printed.pages, one.tighter, one.fits) == (1, True, True)


async def test_what_does_not_fit_stays_the_way_they_want_it() -> None:
    found = await fit(longer(5), replace(STYLES["classic"], one_page=True))
    assert (found.printed.pages, found.tighter, found.fits) == (2, False, False)


async def test_later_pages_say_whose_they_are() -> None:
    found = await fit(longer(10), STYLES["pilot"])
    pages = found.printed.pages
    assert pages > 2
    text = read(found.printed.pdf)
    assert "Mira Lind, page 1" not in text
    for page in range(2, pages + 1):
        assert f"Mira Lind, page {page} of {pages}" in text


async def test_a_letter_makes_do_with_one_page() -> None:
    long = "\n\n".join([LETTER.text.rpartition("\n\nBest")[0], *["I like wind. " * 40] * 4])
    found = await fit(says(long), replace(STYLES["plain"], size=4, spacing="airy"))
    assert (found.printed.pages, found.tighter, found.fits) == (1, True, True)


async def test_room_for_a_signature() -> None:
    without = (await fit(LETTER, STYLES["classic"])).printed.last_page
    signed = (await fit(LETTER, replace(STYLES["classic"], signature=True))).printed.last_page
    assert 0.03 < signed - without < 0.06


async def test_pages_as_pictures() -> None:
    pdf = (await fit(longer(3), STYLES["classic"])).printed.pdf
    first, second = await pictures(pdf)
    assert first != second
    for page in (first, second):
        assert page.startswith(b"\x89PNG\r\n\x1a\n")
        width, height = int.from_bytes(page[16:20]), int.from_bytes(page[20:24])
        assert width == WIDTH and 1.41 < height / width < 1.42


# The program


def starting(tex: str) -> str:
    begin = r"\begin{document}"
    return as_tex(CV, STYLES["classic"]).replace(begin, begin + tex)


async def test_when_latex_gives_up() -> None:
    with pytest.raises(engine.LatexFailed, match="Undefined control sequence"):
        await engine.run(starting(r"\nothing"))


async def test_a_document_that_never_ends(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(engine, "SECONDS", 0.5)
    with pytest.raises(engine.LatexFailed, match="timed out"):
        await engine.run(starting(r"\loop\iftrue\repeat"))


async def test_it_learns_no_secrets(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GROQ_API_KEY", "a-secret")
    seen: dict[str, Any] = {}
    real = engine.subprocess.run

    def watched(command: list[str], **kwargs: Any) -> Any:
        seen.update(kwargs, command=command)
        return real(command, **kwargs)

    monkeypatch.setattr(engine.subprocess, "run", watched)
    await engine.run(as_tex(CV, STYLES["classic"]))
    assert "a-secret" not in str(seen["env"]) and "-no-shell-escape" in seen["command"]


async def test_many_at_once() -> None:
    found = await asyncio.gather(*(fit(CV, design) for design in STYLES.values()))
    assert [each.printed.pages for each in found] == [1] * len(STYLES)


# Word


def word(paper: Paper, design: Design) -> Any:
    return Document(BytesIO(as_word(paper, design)))


def test_a_word_file_follows_the_design() -> None:
    chosen = replace(
        STYLES["classic"], typeface="garamond", colour="blue", paper="letter", margins="wide",
        size=2,
    )  # fmt: skip
    file = word(CV, chosen)
    normal, heading = file.styles["Normal"], file.styles["Heading 1"]
    assert (normal.font.name, normal.font.size.pt) == ("Garamond", 12.5)
    assert (heading.font.small_caps, str(heading.font.color.rgb)) == (True, COLOURS["blue"])
    assert file.paragraphs[0].alignment == WD_PARAGRAPH_ALIGNMENT.CENTER
    page = file.sections[0]
    assert round(page.page_width.cm, 2) == 21.59 and round(page.left_margin.cm, 2) == 2.34


def test_the_same_parts_in_word() -> None:
    order: tuple[Part, ...] = ("project", *(part for part in PARTS if part != "project"))
    file = word(CV, replace(STYLES["compact"], order=order))
    headings = [each.text for each in file.paragraphs if each.style.name == "Heading 1"]
    assert headings == ["Summary", "Projects", "Skills", "Work experience", "Education"]
    texts = [each.text for each in file.paragraphs]
    assert "Software Developer, Saunavuoro Oy, Tampere\tAug 2024 \u2013 Present" in texts
    assert "Languages: English (C1), Finnish (A2)" in texts


def test_a_letter_in_word() -> None:
    texts = [each.text for each in word(LETTER, STYLES["pilot"]).paragraphs]
    assert texts[:3] == [
        "Mira Lind",
        "Backend developer",
        "Tampere, Finland  |  mira@example.com  |  mira.example.com  |  code.example.com/mira",
    ]
    assert "Application for Software Engineer, Data Platform" in texts
    assert "Tuulikello Energy\t24 December 2026" in texts
    assert texts[-1] == "Best regards,\nMira Lind"
    signed = [
        each.text for each in word(LETTER, replace(STYLES["pilot"], signature=True)).paragraphs
    ]
    assert signed[-2:] == ["Best regards,", "Mira Lind"]
