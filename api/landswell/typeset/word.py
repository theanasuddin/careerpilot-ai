"""A CV or a letter as a Word file, for forms that ask for one and for people who want to change
it themselves. It follows the design as far as Word goes: one column, real headings and nothing
in tables or text boxes, so the systems that employers put CVs through can read it.

Import this where it's needed: python-docx takes a while to load.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from io import BytesIO
from typing import Any, Literal

from docx import Document
from docx.document import Document as WordFile
from docx.enum.text import WD_BREAK, WD_LINE_SPACING, WD_PARAGRAPH_ALIGNMENT, WD_TAB_ALIGNMENT
from docx.opc.constants import RELATIONSHIP_TYPE
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.oxml.xmlchemy import BaseOxmlElement
from docx.shared import Cm, Emu, Pt, RGBColor
from docx.text.paragraph import Paragraph
from docx.text.run import Run

from landswell.cv.document import CvEntry, CvSection, CvText
from landswell.cv.wording import WORDINGS
from landswell.typeset.design import (
    COLOURS,
    TYPEFACES,
    Design,
    Squeeze,
    StyleName,
    headings_of,
    measures,
)
from landswell.typeset.ink import Ink
from landswell.typeset.pages import signature
from landswell.typeset.paper import (
    CvPaper,
    Languages,
    LetterPaper,
    Line,
    Own,
    Paper,
    Skills,
    Summary,
    bare,
    parts_of,
    roles_in,
    sentence,
    takes_a_line_each,
    takes_two_lines,
    title_of,
    words_of,
)
from landswell.typeset.words import curly, with_its_unit

_SIZES = {"a4": (Cm(21), Cm(29.7)), "letter": (Cm(21.59), Cm(27.94))}
_BLACK, _QUIET, _FAINT = RGBColor(0, 0, 0), RGBColor(0x59, 0x59, 0x59), RGBColor(0xB3, 0xB3, 0xB3)


@dataclass(frozen=True)
class _Look:
    """What makes a style. The numbers are the ones in its LaTeX."""

    # The name and the headings, next to the size of the text.
    name: float
    heading: float
    # In points: before and after a heading, before each point of a job, and after the job.
    before: float
    after: float
    point: float
    apart: float
    # Where it has its colour. The timeline has it in its dots, which Word goes without.
    colour: Literal["headings", "lines", "both", "none"]
    # What the kinds of skills look like, such as "Programming:".
    kind: Literal["bold", "italic", "quiet"] = "bold"
    # Whether a job says where it was in the same line as what it was.
    in_one_line: bool = False


_LOOKS: dict[StyleName, _Look] = {
    "classic": _Look(1.9, 1.05, 10, 3.5, 1, 5, "both"),
    "shoreline": _Look(2.3, 1.14, 13, 4, 1.5, 6, "lines"),
    "plain": _Look(2.5, 1, 15, 3.5, 2, 8, "headings", kind="italic", in_one_line=True),
    "timeline": _Look(2.2, 1.15, 13, 4, 1.5, 8, "none", kind="quiet"),
    "compact": _Look(2.05, 1, 9, 2.5, 0.5, 4, "headings", in_one_line=True),
}
# Next to the size of the text: the line below the name, the ways to reach someone, headings in
# capitals and the room between those, the text of a letter, and how far points are from the edge.
_HEADLINE, _WAYS, _CAPITALS, _APART, _LETTER, _INDENT = 1.2, 0.93, 0.88, 0.07, 1.05, 1.2
# About how wide a character is in the ways to reach someone, next to the size of the text.
_CHARACTER = 0.46
_BAR = "  |  "


def as_word(paper: Paper, design: Design, squeeze: Squeeze | None = None) -> bytes:
    writer = _Writer(paper, design, squeeze or Squeeze())
    writer.top()
    if isinstance(paper, CvPaper):
        writer.cv(paper)
    else:
        writer.letter(paper)
    return writer.file()


class _Writer:
    def __init__(self, paper: Paper, design: Design, squeeze: Squeeze) -> None:
        self._paper, self._design, self._page = paper, design, measures(design, squeeze)
        self._look, self._together = _LOOKS[design.style], squeeze.together
        self._classic = design.style == "classic"
        self._quiet, self._faint = (_BLACK, _BLACK) if self._classic else (_QUIET, _FAINT)
        # The library's own template is an American one with its name in it, and it leaves out
        # how large the page is shown.
        self._word: WordFile = Document()
        for zoom in self._word.settings.element.iter(qn("w:zoom")):
            zoom.set(qn("w:percent"), "100")
        about, now = self._word.core_properties, datetime.now(UTC)
        about.author = about.last_modified_by = paper.sender.name
        about.title, about.comments = title_of(paper), ""
        about.created = about.modified = now
        self._set_page()
        self._set_text()
        self._set_headings()

    def file(self) -> bytes:
        file = BytesIO()
        self._word.save(file)
        return file.getvalue()

    def _set_page(self) -> None:
        page, side = self._word.sections[0], Cm(self._page.sides)
        width, height = _SIZES[self._design.paper]
        page.page_width, page.page_height = width, height
        page.left_margin = page.right_margin = side
        page.top_margin = page.bottom_margin = Cm(self._page.ends)
        self._width = Emu(width - 2 * side)

    def _set_text(self) -> None:
        styles = self._word.styles
        for language in styles.element.iter(qn("w:lang")):
            language.set(qn("w:val"), WORDINGS[self._paper.written].code)
        share = _LETTER if isinstance(self._paper, LetterPaper) else 1
        normal, points = styles["Normal"], styles["List Bullet"]
        font, space = normal.font, normal.paragraph_format  # type: ignore[attr-defined]
        font.name, font.size = TYPEFACES[self._design.typeface].word, self._size(share)
        space.space_after, space.line_spacing = Pt(0), Pt(self._page.leading * share)
        space.line_spacing_rule = WD_LINE_SPACING.AT_LEAST
        space = points.paragraph_format  # type: ignore[attr-defined]
        space.space_before, space.space_after = self._air(self._look.point), Pt(0)
        self._hang(space, _INDENT)
        # The template has no space between points.
        for apart in points.element.findall(f".//{qn('w:contextualSpacing')}"):
            apart.getparent().remove(apart)

    def _set_headings(self) -> None:
        design, heading = self._design, self._word.styles["Heading 1"]
        accent, coloured = RGBColor.from_string(COLOURS[design.colour]), self._look.colour
        font, written = heading.font, headings_of(design)  # type: ignore[attr-defined]
        font.name, font.bold = TYPEFACES[design.typeface].word, True
        font.size = self._size(_CAPITALS if written == "capitals" else self._look.heading)
        font.small_caps, font.all_caps = written == "small_caps", written == "capitals"
        font.color.rgb = accent if coloured in ("headings", "both") else _BLACK
        looks = heading.element.get_or_add_rPr()
        if written == "capitals":
            _space_out(looks, self._page.size * _APART)
        # The template names a font of its own for headings, and Word takes that one first.
        fonts = looks.get_or_add_rFonts()
        for name in ("asciiTheme", "hAnsiTheme", "eastAsiaTheme", "cstheme"):
            fonts.attrib.pop(qn(f"w:{name}"), None)
        space = heading.paragraph_format  # type: ignore[attr-defined]
        space.space_before = self._air(self._look.before)
        space.space_after = self._air(self._look.after)
        space.keep_with_next = True
        if design.lines:
            line = accent if coloured in ("lines", "both") else _FAINT
            _add_line_under(heading.element.get_or_add_pPr(), line)

    def _air(self, points: float) -> Pt:
        return Pt(points * self._page.air)

    def _size(self, share: float) -> Pt:
        """Next to the text's. Word has half points."""
        return Pt(round(self._page.size * share * 2) / 2)

    def _hang(self, space: Any, share: float) -> None:
        """All lines but the first begin further in."""
        space.left_indent = Pt(self._page.size * share)
        space.first_line_indent = -space.left_indent

    # The top, the same on both

    def top(self) -> None:
        sender = self._paper.sender
        if sender.name:
            name = self._top_line().add_run(sender.name)
            name.bold = self._design.style != "plain"
            name.font.size = self._size(self._look.name)
        if self._paper.headline:
            headline = self._top_line()
            for index, role in enumerate(roles_in(self._paper.headline)):
                if index:
                    self._quietly(headline, _BAR, _HEADLINE, self._faint)
                run = self._quietly(headline, _neat(role), _HEADLINE)
                run.italic = self._design.style == "plain" or None
        ways, links = sender.ways, [(bare(address), address) for address in sender.links]
        # In one line if it fits, as far as that can be told without the typeface.
        length = len(_BAR.join(text for text, _ in ways + links))
        fits = length * self._page.size * _CHARACTER < self._width.pt
        lines = [each for each in ([ways + links] if fits else [ways, links]) if each]
        for index, line in enumerate(lines):
            self._ways(line).paragraph_format.space_before = self._air(0 if index else 2)

    def _top_line(self) -> Paragraph:
        paragraph = self._word.add_paragraph()
        if self._design.name == "centre":
            paragraph.alignment = WD_PARAGRAPH_ALIGNMENT.CENTER
        return paragraph

    def _ways(self, ways: Sequence[tuple[str, str]]) -> Paragraph:
        paragraph = self._top_line()
        for index, (text, address) in enumerate(ways):
            if index:
                self._quietly(paragraph, _BAR, _WAYS, self._faint)
            run = self._quietly(paragraph, text, _WAYS)
            if address:
                _make_link(paragraph, run, address)
        return paragraph

    def _quietly(
        self, paragraph: Paragraph, text: str, share: float = 1, colour: RGBColor | None = None
    ) -> Run:
        run = paragraph.add_run(text)
        run.font.color.rgb = colour or self._quiet
        if share != 1:
            run.font.size = self._size(share)
        return run

    # A CV

    def cv(self, paper: CvPaper) -> None:
        for part in parts_of(paper.cv, self._design):
            self._word.add_heading(part.heading, 1)
            if isinstance(part, Summary):
                for index, lines in enumerate(part.paragraphs):
                    self._text(lines).paragraph_format.space_before = self._air(3 if index else 0)
            elif isinstance(part, Languages):
                self._word.add_paragraph(", ".join(part.names))
            elif isinstance(part, Skills):
                self._skills(part.lines)
            elif isinstance(part, Own) and len(part.lines) == 1:
                self._text(list(part.lines))
            elif isinstance(part, Own):
                for line in part.lines:
                    self._hang(self._word.add_paragraph(_neat(line)).paragraph_format, 1)
            else:
                self._section(part)

    def _skills(self, lines: tuple[Line, ...]) -> None:
        paragraph = None
        for line in lines:
            if paragraph and self._together:
                paragraph.add_run(". ")
            else:
                paragraph = self._word.add_paragraph()
                if line.kind and not self._together:
                    self._hang(paragraph.paragraph_format, 1)
            if line.kind:
                kind, look = paragraph.add_run(f"{line.kind}:"), self._look.kind
                kind.bold, kind.italic = look == "bold" or None, look == "italic" or None
                if look == "quiet":
                    kind.font.color.rgb = self._quiet
                paragraph.add_run(" ")
            paragraph.add_run(_neat(", ".join(line.names)))

    def _section(self, section: CvSection) -> None:
        for entry in section.entries:
            if takes_a_line_each(section):
                self._title(entry, entry.place)
            elif takes_two_lines(section) and not self._look.in_one_line:
                self._entry([self._title(entry), *self._place(entry)], entry.lines)
            elif self._together and not takes_two_lines(section):
                said = " ".join(sentence(line.text) for line in entry.lines)
                self._entry([self._title(entry, entry.place, entry.url, said)], ())
            else:
                self._entry([self._title(entry, entry.place, entry.url)], entry.lines)

    def _entry(self, top: list[Paragraph], lines: tuple[CvText, ...]) -> None:
        points = [self._word.add_paragraph(_neat(line.text), "List Bullet") for line in lines]
        paragraphs = top + points
        # The title of a job doesn't stay behind on the page before it.
        for paragraph in paragraphs[:-1][:2]:
            paragraph.paragraph_format.keep_with_next = True
        paragraphs[-1].paragraph_format.space_after = self._air(self._look.apart)

    def _row(self) -> Paragraph:
        """What comes after a tab stands at the right edge."""
        row = self._word.add_paragraph()
        row.paragraph_format.tab_stops.add_tab_stop(self._width, WD_TAB_ALIGNMENT.RIGHT)
        return row

    def _title(
        self, entry: CvEntry, place: str = "", url: str | None = None, said: str = ""
    ) -> Paragraph:
        top = self._row()
        top.add_run(_neat(entry.title)).bold = True
        if place:
            top.add_run(_neat(f", {place}"))
        if url:
            top.add_run(", ")
            _make_link(top, top.add_run(bare(url)), url)
        # What takes more than a line can't have its dates at the right edge.
        if entry.when:
            self._quietly(top, f" ({entry.when})" if said else f"\t{entry.when}")
        if said:
            top.add_run(_neat(f": {said}"))
        return top

    def _place(self, entry: CvEntry) -> list[Paragraph]:
        """The line below the title, if there's something to put in it."""
        # The classic style has the town at the right edge.
        place, town = (entry.organization, entry.location) if self._classic else (entry.place, "")
        if not (place or town or entry.url):
            return []
        where = self._row()
        if place:
            self._beside(where, place)
        if entry.url:
            if place:
                self._quietly(where, _BAR, _WAYS, self._faint)
            _make_link(where, self._quietly(where, bare(entry.url), _WAYS), entry.url)
        if town:
            self._beside(where, f"\t{town}")
        return [where]

    def _beside(self, paragraph: Paragraph, text: str) -> None:
        """Where something was, next to what it was."""
        self._quietly(paragraph, _neat(text)).italic = self._classic or None

    # A letter

    def letter(self, paper: LetterPaper) -> None:
        self._word.add_heading(_neat(paper.subject), 1)
        to = self._row()
        to.add_run(_neat(paper.company)).bold = True
        self._quietly(to, f"\t{paper.date}")
        if paper.place:
            to = self._word.add_paragraph()
            self._beside(to, paper.place)
        to.paragraph_format.space_after = self._air(12)
        *text, end = paper.paragraphs or [[]]
        for lines in text:
            self._text(lines).paragraph_format.space_after = Pt(self._page.leading * 0.6)
        if self._design.signature and len(end) > 1:
            goodbye = self._text(end[:-1])
            if paper.ink:
                self._sign(paper.ink)
            else:
                goodbye.paragraph_format.space_after = Cm(1.2)
            end = end[-1:]
        self._text(end)

    def _sign(self, ink: Ink) -> None:
        line = self._word.add_paragraph()
        line.paragraph_format.space_before = line.paragraph_format.space_after = Pt(3)
        picture = line.add_run().add_picture(BytesIO(signature(ink)), width=Cm(ink.size[0]))
        for side in "LRTB":
            # LibreOffice would leave some room around it.
            picture._inline.set(f"dist{side}", "0")
        # What it is, for whoever has the letter read to them.
        words = words_of(self._paper, self._design)
        picture._inline.docPr.set("descr", f"{words.signature} {self._paper.sender.name}")

    def _text(self, lines: list[str]) -> Paragraph:
        paragraph = self._word.add_paragraph()
        # Word stretches a line that ends in a break, like "Kind regards,", to the full width.
        if self._design.justified and len(lines) == 1:
            paragraph.alignment = WD_PARAGRAPH_ALIGNMENT.JUSTIFY
        for index, line in enumerate(lines):
            if index:
                paragraph.add_run().add_break(WD_BREAK.LINE)
            paragraph.add_run(_neat(line))
        return paragraph


def _neat(text: str) -> str:
    """With the apostrophes that books have, too. LaTeX's typefaces do that by themselves."""
    return with_its_unit(curly(text).replace("'", "\u2019"))


def _make_link(paragraph: Paragraph, run: Run, address: str) -> None:
    """The library can read links, but it can't write them."""
    link = OxmlElement("w:hyperlink")
    goes = paragraph.part.relate_to(address, RELATIONSHIP_TYPE.HYPERLINK, is_external=True)
    link.set(qn("r:id"), goes)
    link.append(run._r)
    paragraph._p.append(link)


def _space_out(looks: Any, points: float) -> None:
    """More room between the letters. The library can't do this either."""
    spacing = OxmlElement("w:spacing")
    spacing.set(qn("w:val"), str(round(points * 20)))
    # Word is strict about the order. It goes before the size.
    looks.find(qn("w:sz")).addprevious(spacing)


def _add_line_under(properties: BaseOxmlElement, colour: RGBColor) -> None:
    borders, line = OxmlElement("w:pBdr"), OxmlElement("w:bottom")
    for name, value in (("val", "single"), ("sz", "4"), ("space", "1"), ("color", str(colour))):
        line.set(qn(f"w:{name}"), value)
    borders.append(line)
    # This has a place of its own, too.
    properties.insert_element_before(borders, "w:tabs", "w:spacing", "w:jc", "w:outlineLvl")
