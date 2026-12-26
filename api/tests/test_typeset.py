"""CVs and letters on paper: what LaTeX makes of someone's words, choices and pages."""

import asyncio
import re
from dataclasses import replace
from datetime import date
from io import BytesIO
from pathlib import Path
from typing import Any

import pypdfium2 as pdfium
import pytest
from docx import Document
from docx.enum.text import WD_PARAGRAPH_ALIGNMENT
from docx.oxml.ns import qn
from pydantic import ValidationError

from landswell.cv.document import CvSection, CvText
from landswell.db.models import ProfileItem
from landswell.documents.draft import draft_from_rules
from landswell.documents.extract import extract, read_pdf
from landswell.typeset import engine
from landswell.typeset.advice import Advice, advise, years_of_work
from landswell.typeset.design import (
    COLOURS,
    PARTS,
    STYLES,
    TYPEFACES,
    Choices,
    Design,
    Part,
    Squeeze,
    StyleName,
    TypefaceName,
)
from landswell.typeset.engine import FOLDER, run
from landswell.typeset.example import example_cv, example_letter
from landswell.typeset.fit import STEPS, fit
from landswell.typeset.pages import WIDTH, in_one, pictures
from landswell.typeset.paper import CvPaper, LetterPaper, Paper, parts_of
from landswell.typeset.plain import as_text
from landswell.typeset.tex import HEAD, as_tex, left_out
from landswell.typeset.word import as_word
from landswell.typeset.words import EVERY_SIGN, latex, unprintable

TODAY = date(2026, 12, 24)
# These may come back as another sign that says the same: quotation marks, hyphens, small
# numbers, the Greek letter in "microseconds", and letters that two alphabets share.
ALIKE = "\"'\u02bc\u2010\u2011\u2012\u00b9\u00b2\u00b3\u00b5\u03bc\u0132\u0133\u0162"
CV, LETTER = example_cv(TODAY), example_letter(TODAY)


def says(text: str, paper: LetterPaper = LETTER) -> LetterPaper:
    return replace(paper, text=text)


def longer(times: int) -> CvPaper:
    """The same CV with more jobs on it. Three times make a page and a few lines, seven make two
    pages, and eight make two and a few lines."""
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
    assert (FOLDER / "landswell.ini").read_text() == f"{HEAD}\\dump\n"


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


def test_words_that_stay_together() -> None:
    assert latex("I cut it from 9 hours to 40 seconds.") == ("I~cut it from 9~hours to 40~seconds.")
    assert latex("What I do in a week (a small one)") == "What I~do in a~week (a~small~one)"
    # Only pairs, so that a row of them can still end a line, and no long word.
    assert latex("a a a a or 3 4 5 of this") == "a~a a~a or 3 4 5~of~this"
    assert "~" not in latex("I antidisestablishmentarianistically")
    # And with what stands behind it or before it.
    assert latex("It fell 5 % to \u20ac 500 in 300 ms.") == (
        "It fell 5~\\% to \\texteuro{}~500 in 300~ms."
    )
    # A number in groups is one word.
    assert latex("Call (09) 123 4567 or +358 40 123 4567 today") == (
        "Call (09)~123~4567~or +358~40~123~4567~today"
    )
    assert latex("Read 1 200 000 lines") == "Read 1~200~000~lines"
    assert latex("In Turku 2019 - 2021 and later") == "In Turku 2019 - 2021~and~later"
    assert latex("Python") == "Python" and latex("Node.js 22") == "Node.js~22"


@pytest.mark.parametrize("style", STYLES)
async def test_no_word_is_left_alone_on_a_line(style: StyleName) -> None:
    said = "Rebuilt the pages where people pay for the sauna and the laundry room they share, with "
    jobs, *others = CV.cv.sections
    points = tuple(CvText(f"{said}{'more ' * more}than one test") for more in range(1, 12))
    entry = replace(jobs.entries[0], lines=points)
    cv = replace(CV.cv, sections=(replace(jobs, entries=(entry,)), *others))
    file = extract((await fit(replace(CV, cv=cv), STYLES[style])).printed.pdf)
    lines = [line.strip() for line in file.text.splitlines()]
    assert sum(line.endswith("one test") for line in lines) == len(points)


def test_characters_no_typeface_has() -> None:
    assert unprintable("Caf\u00e9, \u0106iri\u0107, 5 \u2264 6") == []
    assert unprintable("Hi \U0001f600 \u4f60\u597d \u4f60") == ["\U0001f600", "\u4f60", "\u597d"]
    assert latex("Hi \U0001f600!") == "Hi~!"
    design = STYLES["classic"]
    assert left_out(says("Thanks \U0001f64f"), design) == ["\U0001f64f"]
    assert left_out(CV, design) == left_out(LETTER, design) == []
    # What someone calls a part of their CV is on it as well.
    called = replace(design, called={"en": {"skills": "My toolbox \U0001f6e0"}})
    assert left_out(CV, called) == ["\U0001f6e0"]


# What people choose


def test_choices_stay_when_the_style_changes() -> None:
    chosen = Choices(style="shoreline", typeface="charter", size=2)
    assert chosen.design("en") == replace(STYLES["shoreline"], typeface="charter", size=2)
    # Its name of before.
    assert Choices.model_validate({"style": "pilot"}).style == "shoreline"
    assert chosen.model_copy(update={"style": "plain"}).design("en") == replace(
        STYLES["plain"], typeface="charter", size=2
    )
    assert Choices().design("en") == STYLES["classic"]


@pytest.mark.parametrize(
    "wrong",
    [
        {"style": "fancy"},
        {"typeface": "comic_sans"},
        {"colour": "#ff0000"},
        {"size": 9},
        {"order": [*PARTS[:-1], "skills"]},
    ],
)
def test_choices_that_do_not_exist(wrong: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        Choices(**wrong)


def test_an_order_from_before_there_was_another_part() -> None:
    before = [part for part in PARTS if part not in ("skills", "own")]
    assert Choices.model_validate({"order": ["skills", *before]}).order == (
        "skills",
        *before,
        "own",
    )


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


async def test_skills_in_ones_own_words_have_a_kind() -> None:
    few = replace(CV.cv, skills=("Java 17", "Python (pandas)", "AutoCAD", "QGIS"))
    text = await text_of(replace(CV, cv=few))
    assert "Programming: Java 17, Python (pandas)" in text
    assert "Engineering: AutoCAD, QGIS" in text


async def test_only_so_many_skills() -> None:
    # Nothing on the CV shows the last two of the twelve.
    few = replace(STYLES["classic"], most_skills=10)
    word = "\n".join(paragraph.text for paragraph in Document(BytesIO(as_word(CV, few))).paragraphs)
    for text in (await text_of(CV, few), as_text(CV, few), word):
        assert "TypeScript" in text
        assert "GitHub Actions" not in text and "Linux" not in text


@pytest.mark.parametrize(
    ("points", "alike"),
    [
        (["Built it.", "Ran it", "Sold it."], ["Built it.", "Ran it.", "Sold it."]),
        (["Built it.", "Ran it", "Sold it"], ["Built it", "Ran it", "Sold it"]),
        # Several sentences need their full stops, and decide when it's a tie.
        (["Built it. Ran it", "Sold it", "Left"], ["Built it. Ran it.", "Sold it", "Left"]),
        (["Built it. Ran it.", "Sold it", "Left."], ["Built it. Ran it.", "Sold it.", "Left."]),
        # These have an end of their own, whatever the others do.
        (
            ["Built it", "Ran it", "Sold it in the U.S.", "Used Kafka, Spark etc.", "And more..."],
            ["Built it", "Ran it", "Sold it in the U.S.", "Used Kafka, Spark etc.", "And more..."],
        ),
        (
            ["Moved it to Python 3.12.", "See code.example.com/mira", "Why not?", "Cut it by 40%"],
            ["Moved it to Python 3.12", "See code.example.com/mira", "Why not?", "Cut it by 40%"],
        ),
    ],
)
def test_points_end_alike(points: list[str], alike: list[str]) -> None:
    [jobs, *_] = CV.cv.sections
    entry = replace(jobs.entries[0], lines=tuple(map(CvText, points)))
    cv = replace(CV.cv, skills=(), sections=(replace(jobs, entries=(entry,)),), speaks=())
    [_, section] = parts_of(cv, STYLES["classic"])
    assert isinstance(section, CvSection)
    assert [line.text for line in section.entries[0].lines] == alike


async def test_a_cv_with_next_to_nothing_on_it() -> None:
    empty = replace(
        CV.cv, headline=CvText(""), summary=CvText(""), skills=(), sections=(), speaks=()
    )
    sender = replace(CV.sender, name="", place="", links=())
    for design in STYLES.values():
        printed = (await fit(CvPaper(empty, sender), design)).printed
        assert printed.pages == 1 and printed.last_page < 0.2


# Pages


@pytest.mark.parametrize(
    ("length", "uploaded", "years", "expected"),
    [
        # It's fine the way it is.
        (0.7, 1, 1.0, None),
        (1.5, 2, 9.0, None),
        (1.9, 1, 1.0, None),
        (2.0, None, 20.0, None),
        # One page, and why.
        (1.6, 1, 9.0, Advice(1, "uploaded")),
        (1.6, 2, 3.0, Advice(1, "early")),
        (1.2, None, 9.0, Advice(1, "nearly")),
        # Too long, and whether two are possible.
        (2.6, 1, 3.0, Advice(2, "long")),
        (4.5, 4, 25.0, Advice(None, "long")),
    ],
)
def test_how_many_pages_suit_someone(
    length: float, uploaded: int | None, years: float, expected: Advice | None
) -> None:
    assert advise(length, uploaded, years) == expected


def test_years_in_any_kind_of_job() -> None:
    def job(start: str, end: str | None, kind: str = "experience") -> ProfileItem:
        return ProfileItem(kind=kind, title="Baker", start_date=start, end_date=end)

    items = [
        job("2020-01", "2021-12"),
        job("2021-07", "2022-06"),
        job("2010-01", "2019-12", "volunteering"),
    ]
    assert years_of_work(items, TODAY) == 2.5
    assert years_of_work([], TODAY) == 0


async def test_a_few_lines_do_not_get_a_page_of_their_own() -> None:
    roomy = replace(STYLES["timeline"], size=4)
    found = await fit(CV, roomy)
    assert (found.printed.pages, found.tighter, found.fits) == (1, True, True)
    # Only the space is less. The text is as large as they wanted it.
    assert found.squeeze.size == 0


@pytest.mark.parametrize("style", STYLES)
async def test_as_few_pages_as_they_want(style: StyleName) -> None:
    for times, most in ((3, 1), (8, 2)):
        long, design = longer(times), STYLES[style]
        needed = await fit(long, design)
        assert needed.fits and needed.length > most - (style == "compact")
        found = await fit(long, replace(design, pages=most))
        assert (found.printed.pages <= most, found.fits) == (True, True)
        assert found.length == needed.length
        # Nothing is missing, however close it all stands.
        text = read(found.printed.pdf)
        for section in long.cv.sections:
            for entry in section.entries:
                assert entry.title in text and entry.when in text
                assert all(line.text.replace("'", "\u2019") in text for line in entry.lines)
    # More than it needs doesn't stretch it.
    found = await fit(CV, replace(STYLES[style], pages=3))
    assert (found.printed.pages, found.tighter, found.fits) == (1, False, True)


async def test_room_to_spare() -> None:
    """For Word, whose typefaces are wider."""
    long, design = longer(3), replace(STYLES["classic"], pages=1)
    tight, loose = await fit(long, design), await fit(long, design, 0.85)
    assert tight.printed.last_page > 0.85 >= loose.printed.last_page
    assert STEPS.index(loose.squeeze) > STEPS.index(tight.squeeze)
    # When even the closest leaves less than that, it has to do.
    closest = await fit(long, design, 0.5)
    assert closest.squeeze == STEPS[-1] and closest.fits
    # It changes nothing for what's short, or has no number of pages to keep to.
    assert not (await fit(CV, design, 0.92)).tighter
    assert (await fit(long, STYLES["classic"], 0.5)).squeeze == Squeeze()


async def test_what_does_not_fit_stays_the_way_they_want_it() -> None:
    found = await fit(longer(7), replace(STYLES["classic"], pages=1))
    assert (found.printed.pages, found.tighter, found.fits) == (2, False, False)


@pytest.mark.parametrize("style", STYLES)
async def test_the_closest_can_still_be_read(style: StyleName) -> None:
    """By the software that employers put CVs through, and in the order it's meant."""
    closest = STEPS[-1]
    assert closest.together
    file = extract((await run(as_tex(CV, STYLES[style], closest))).pdf)
    text = re.sub(r"\s+", " ", file.text)
    assert "Programming: Python, SQL, Java, TypeScript. Web and mobile: FastAPI" in text
    assert "Bus times on a map: Shows where the buses" in text
    assert "Leaflet. Reads their positions" in text
    draft = draft_from_rules(file.text.split("\n"), file.links, "en")
    assert set(CV.cv.skills) <= set(draft.skills)
    assert [(each.code, each.level) for each in draft.languages] == [("en", "c1"), ("fi", "a2")]


async def test_later_pages_say_whose_they_are() -> None:
    found = await fit(longer(10), STYLES["shoreline"])
    pages = found.printed.pages
    assert pages > 2
    text = read_pdf(found.printed.pdf).text
    assert "Mira Lind, page 1" not in text
    for page in range(2, pages + 1):
        assert f"Mira Lind, page {page} of {pages}" in text


async def test_a_letter_makes_do_with_one_page() -> None:
    long = "\n\n".join([LETTER.text.rpartition("\n\nBest")[0], *["I like wind. " * 40] * 4])
    found = await fit(says(long), replace(STYLES["plain"], size=4, spacing="airy"))
    assert (found.printed.pages, found.tighter, found.fits) == (1, True, True)


async def test_a_short_letter_gets_more_room() -> None:
    usual = await run(as_tex(LETTER, STYLES["shoreline"]))
    found = await fit(LETTER, STYLES["shoreline"])
    assert usual.last_page < 0.6 and usual.last_page < found.printed.last_page < 0.8
    assert (found.tighter, found.fits, found.squeeze.size) == (False, True, 0)
    # Unless they want everything close.
    tight = await fit(LETTER, replace(STYLES["shoreline"], spacing="tight"))
    assert tight.squeeze == Squeeze()


async def test_room_for_a_signature() -> None:
    without = (await fit(LETTER, STYLES["classic"])).printed.last_page
    signed = (await fit(LETTER, replace(STYLES["classic"], signature=True))).printed.last_page
    assert 0.03 < signed - without < 0.06


async def test_a_letter_with_the_cv_behind_it() -> None:
    letter = replace(LETTER, sender=replace(LETTER.sender, links=()), with_cv=True)
    cv = replace(CV, sender=replace(CV.sender, email=""))
    design = STYLES["shoreline"]
    first, second = (await fit(letter, design)).printed, (await fit(cv, design)).printed
    both = extract(await in_one(first.pdf, second.pdf))
    assert both.pages == 2
    assert both.text == f"{extract(first.pdf).text}\n{extract(second.pdf).text}"
    # The links of both work, and it's called what it is.
    assert [link.url for link in both.links] == ["mailto:mira@example.com", *CV.sender.links]
    with pdfium.PdfDocument(await in_one(first.pdf, second.pdf)) as document:
        about = document.get_metadata_dict()
    assert about["Title"] == "Mira Lind, application, Tuulikello Energy"
    assert about["Author"] == "Mira Lind"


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


async def test_how_full_the_last_page_is() -> None:
    page, end = r"\vbox to \textheight{\vfil}", r"\end{document}"
    # Space at the end needs no other page.
    full = await engine.run(starting(rf"{page}\newpage{page}\vskip 20pt{end}"))
    assert (full.pages, full.last_page) == (2, 1)
    over = await engine.run(starting(rf"{page}\penalty0\vbox to 80pt{{\vfil}}{end}"))
    assert over.pages == 2 and 0.05 < over.last_page < 0.2


async def test_what_the_program_may_know(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GROQ_API_KEY", "a-secret")
    seen: dict[str, Any] = {}
    real = engine.subprocess.run

    def watched(command: list[str], **kwargs: Any) -> Any:
        seen.update(kwargs, command=command)
        return real(command, **kwargs)

    monkeypatch.setattr(engine.subprocess, "run", watched)
    await engine.run(as_tex(CV, STYLES["classic"]))
    assert "a-secret" not in str(seen["env"]) and "-no-shell-escape" in seen["command"]
    # With this, it would look at what else is in the folder that all documents are made in, and
    # stop when one of them is done and gone.
    assert "-synctex=0" in seen["command"]


async def test_many_at_once() -> None:
    found = await asyncio.gather(*(fit(CV, design) for design in STYLES.values()))
    assert [each.printed.pages for each in found] == [1] * len(STYLES)


# Word


def word(paper: Paper, design: Design, squeeze: Squeeze | None = None) -> Any:
    return Document(BytesIO(as_word(paper, design, squeeze)))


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


def test_a_word_file_is_as_close_as_the_pdf() -> None:
    [project] = [section for section in CV.cv.sections if section.kind == "project"]
    linked = replace(project.entries[0], url="https://code.example.com/mira/bus-times")
    sections = [
        replace(section, entries=(linked,)) if section.kind == "project" else section
        for section in CV.cv.sections
    ]
    cv = replace(CV, cv=replace(CV.cv, sections=tuple(sections)))
    title = "Bus times on a map, code.example.com/mira/bus-times"
    file = word(cv, STYLES["classic"])
    texts = [each.text for each in file.paragraphs]
    assert f"{title}\t2024" in texts and "Tampere University\tTampere" in texts
    assert "Programming: Python, SQL, Java, TypeScript" in texts

    close = word(cv, STYLES["classic"], STEPS[-1])
    texts = [each.text for each in close.paragraphs]
    said = " ".join(line.text for line in linked.lines).replace("'", "\u2019")
    assert f"{title} (2024): {said}" in texts and "Tampere University\tTampere" in texts
    [skills] = [text for text in texts if text.startswith("Programming: ")]
    assert "TypeScript. Web and mobile: FastAPI" in skills
    assert close.styles["Normal"].font.size.pt == file.styles["Normal"].font.size.pt - 1.5
    assert close.sections[0].left_margin < file.sections[0].left_margin


@pytest.mark.parametrize("style", STYLES)
def test_word_has_the_spaces_of_the_style(style: StyleName) -> None:
    """Those that its LaTeX has, so that a file is about as long as the PDF."""
    tex = (Path(engine.__file__).with_name("styles") / f"{style}.tex").read_text()
    file = word(CV, STYLES[style])
    heading, point = file.styles["Heading 1"], file.styles["List Bullet"]
    [before] = re.findall(r"\\cvapart\{([\d.]+)pt\}", tex)
    assert heading.paragraph_format.space_before.pt == float(before)
    [name] = re.findall(r"\\cvfont\{([\d.]+)\}(?:\\bfseries)?(?:\\textls\[-15\]\{)?#1", tex)[:1]
    size = file.styles["Normal"].font.size.pt
    assert abs(file.paragraphs[0].runs[0].font.size.pt - float(name) * size) <= 0.25
    # Two points in a row have their space, too.
    assert point.paragraph_format.space_before.pt > 0
    assert not point.element.findall(f".//{qn('w:contextualSpacing')}")


def test_what_is_strict_in_a_word_file() -> None:
    """Word can refuse a file when these aren't in their order."""
    design = replace(STYLES["classic"], typeface="inter")
    heading = word(CV, design).styles["Heading 1"].element
    order = [each.tag.partition("}")[2] for each in heading.pPr]
    assert order.index("pBdr") < order.index("spacing") < order.index("outlineLvl")
    order = [each.tag.partition("}")[2] for each in heading.rPr]
    assert order.index("color") < order.index("spacing") < order.index("sz")
    # Inter has no small capitals, so these are capitals, as in the PDF.
    assert heading.rPr.find(qn("w:caps")) is not None
    assert as_tex(CV, design).count(r"\MakeUppercase") == 1


def test_ways_to_reach_someone_in_word() -> None:
    links = ("https://www.linkedin.com/in/mira-lind-example", "https://github.com/mira-example")
    many = replace(CV.sender, phone="+358 40 555 0100", links=links)
    top = [each.text for each in word(replace(CV, sender=many), STYLES["classic"]).paragraphs[:5]]
    assert top[2:] == [
        "Tampere, Finland  |  +358 40 555 0100  |  mira@example.com",
        "linkedin.com/in/mira-lind-example  |  github.com/mira-example",
        "Summary",
    ]
    unknown = replace(CV.sender, name="", place="", phone="", email="", links=())
    texts = [
        each.text for each in word(replace(CV, sender=unknown), STYLES["shoreline"]).paragraphs
    ]
    assert texts[:2] == ["Backend developer", "Summary"]


def test_quotation_marks_in_word() -> None:
    texts = [each.text for each in word(says('I\'d say "yes".'), STYLES["plain"]).paragraphs]
    assert texts[-1] == "I\u2019d say \u201cyes\u201d."


def test_numbers_and_their_units_in_word() -> None:
    """Only units: a search for "5 years" doesn't find a space that no line ends at."""
    said = "It fell 5 % to \u20ac 500, in 300 ms and 5 years. Call +358 40 555 0100 at 9 am."
    texts = [each.text for each in word(says(said), STYLES["plain"]).paragraphs]
    assert texts[-1].replace("\u00a0", "~") == (
        "It fell 5~% to \u20ac~500, in 300~ms and 5 years. Call +358 40 555 0100 at 9~am."
    )


def test_a_letter_in_word() -> None:
    texts = [each.text for each in word(LETTER, STYLES["shoreline"]).paragraphs]
    assert texts[:3] == [
        "Mira Lind",
        "Backend developer",
        "Tampere, Finland  |  mira@example.com  |  mira.example.com  |  code.example.com/mira",
    ]
    assert "Application for Software Engineer, Data Platform" in texts
    assert "Tuulikello Energy\t24 December 2026" in texts
    assert texts[-1] == "Best regards,\nMira Lind"
    signed = [
        each.text for each in word(LETTER, replace(STYLES["shoreline"], signature=True)).paragraphs
    ]
    assert signed[-2:] == ["Best regards,", "Mira Lind"]
