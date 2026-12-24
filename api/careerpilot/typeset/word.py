"""A CV or a letter as a Word file, for forms that ask for one and for people who want to change
it themselves. It follows the design as far as Word goes: one column, real headings and nothing
in tables or text boxes, so the systems that employers put CVs through can read it.

Import this where it's needed: python-docx takes a while to load.
"""

from datetime import UTC, datetime
from io import BytesIO

from docx import Document
from docx.document import Document as WordFile
from docx.enum.text import WD_BREAK, WD_LINE_SPACING, WD_PARAGRAPH_ALIGNMENT, WD_TAB_ALIGNMENT
from docx.opc.constants import RELATIONSHIP_TYPE
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.oxml.xmlchemy import BaseOxmlElement
from docx.shared import Cm, Pt, RGBColor
from docx.text.paragraph import Paragraph
from docx.text.run import Run

from careerpilot.cv.document import CvEntry, CvSection, CvText
from careerpilot.typeset.design import COLOURS, TYPEFACES, Design, Squeeze, StyleName, measures
from careerpilot.typeset.paper import (
    CvPaper,
    Languages,
    LetterPaper,
    Line,
    Paper,
    Skills,
    bare,
    paragraphs,
    parts_of,
    sentence,
    takes_a_line_each,
    takes_two_lines,
)

_SIZES = {"a4": (Cm(21), Cm(29.7)), "letter": (Cm(21.59), Cm(27.94))}
_BLACK, _QUIET, _FAINT = RGBColor(0, 0, 0), RGBColor(0x59, 0x59, 0x59), RGBColor(0xB3, 0xB3, 0xB3)
# Where a style has its colour. The timeline has it in its dots, which Word goes without.
_IN_HEADINGS: set[StyleName] = {"classic", "plain", "compact"}
_IN_LINES: set[StyleName] = {"classic", "pilot"}
# These say where a job was in the same line as what it was.
_IN_ONE_LINE: set[StyleName] = {"plain", "compact"}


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
        self._together = squeeze.together
        self._quiet = _BLACK if design.style == "classic" else _QUIET
        # The library's own template is an American one with its name in it.
        self._word: WordFile = Document()
        about, now = self._word.core_properties, datetime.now(UTC)
        about.author = about.last_modified_by = paper.sender.name
        about.title, about.comments = paper.title, ""
        about.created = about.modified = now
        self._set_page()
        self._set_styles()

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
        self._width = width - 2 * side

    def _set_styles(self) -> None:
        design, styles = self._design, self._word.styles
        for language in styles.element.iter(qn("w:lang")):
            language.set(qn("w:val"), "en-GB")
        normal, face = styles["Normal"], TYPEFACES[design.typeface].word
        normal.font.name, normal.font.size = face, Pt(self._page.size)  # type: ignore[attr-defined]
        space = normal.paragraph_format  # type: ignore[attr-defined]
        space.space_after, space.line_spacing = Pt(0), Pt(self._page.leading)
        space.line_spacing_rule = WD_LINE_SPACING.AT_LEAST
        styles["List Bullet"].paragraph_format.space_after = self._air(1.5)  # type: ignore[attr-defined]

        heading, accent = styles["Heading 1"], RGBColor.from_string(COLOURS[design.colour])
        font = heading.font  # type: ignore[attr-defined]
        font.name, font.size, font.bold = face, Pt(round(self._page.size * 1.1 * 2) / 2), True
        font.small_caps = design.headings == "small_caps"
        font.all_caps = design.headings == "capitals"
        font.color.rgb = accent if design.style in _IN_HEADINGS else _BLACK
        # The template names a font of its own for headings, and Word takes that one first.
        fonts = heading.element.get_or_add_rPr().get_or_add_rFonts()
        for name in ("asciiTheme", "hAnsiTheme", "eastAsiaTheme", "cstheme"):
            fonts.attrib.pop(qn(f"w:{name}"), None)
        space = heading.paragraph_format  # type: ignore[attr-defined]
        space.space_before, space.space_after = self._air(11), self._air(4)
        space.keep_with_next = True
        if design.lines:
            line = accent if design.style in _IN_LINES else _FAINT
            _add_line_under(heading.element.get_or_add_pPr(), line)

    def _air(self, points: float) -> Pt:
        return Pt(points * self._page.air)

    # The top, the same on both

    def top(self) -> None:
        sender = self._paper.sender
        if sender.name:
            name = self._centred(self._word.add_paragraph()).add_run(sender.name)
            name.bold = self._design.style != "plain"
            name.font.size = Pt(round(self._page.size * 2.1))
        if self._paper.headline:
            headline = self._centred(self._word.add_paragraph()).add_run(self._paper.headline)
            headline.italic = self._design.style == "plain"
            headline.font.size = Pt(round(self._page.size * 1.2 * 2) / 2)
            headline.font.color.rgb = self._quiet
        contact = self._centred(self._word.add_paragraph())
        contact.paragraph_format.space_before = self._air(2)
        ways = [(sender.place, ""), (sender.phone, ""), (sender.email, f"mailto:{sender.email}")]
        ways += [(bare(address), address) for address in sender.links]
        for index, (text, address) in enumerate(way for way in ways if way[0]):
            if index:
                self._small(contact, "  |  ")
            run = self._small(contact, text)
            if address:
                _make_link(contact, run, address)

    def _centred(self, paragraph: Paragraph) -> Paragraph:
        if self._design.name == "centre":
            paragraph.alignment = WD_PARAGRAPH_ALIGNMENT.CENTER
        return paragraph

    def _small(self, paragraph: Paragraph, text: str) -> Run:
        run = paragraph.add_run(text)
        run.font.size = Pt(round(self._page.size * 0.93 * 2) / 2)
        run.font.color.rgb = self._quiet
        return run

    # A CV

    def cv(self, paper: CvPaper) -> None:
        if summary := paragraphs(paper.cv.summary.text):
            self._word.add_heading("Summary", 1)
            for lines in summary:
                self._text(lines)
        for part in parts_of(paper.cv, self._design):
            if isinstance(part, Skills):
                self._word.add_heading("Skills", 1)
                self._skills(part.lines)
            elif isinstance(part, Languages):
                self._word.add_heading("Languages", 1)
                self._word.add_paragraph(", ".join(part.names))
            else:
                self._section(part)

    def _skills(self, lines: tuple[Line, ...]) -> None:
        paragraph = self._word.add_paragraph()
        for index, line in enumerate(lines):
            if index and self._together:
                paragraph.add_run(". ")
            elif index:
                paragraph = self._word.add_paragraph()
            if line.kind:
                paragraph.add_run(f"{line.kind}: ").bold = True
            paragraph.add_run(", ".join(line.names))

    def _section(self, section: CvSection) -> None:
        self._word.add_heading(section.heading, 1)
        for entry in section.entries:
            if takes_a_line_each(section):
                self._title(entry, entry.place)
            elif takes_two_lines(section) and self._design.style not in _IN_ONE_LINE:
                self._entry([self._title(entry), *self._place(entry)], entry.lines)
            elif self._together and not takes_two_lines(section):
                said = " ".join(sentence(line.text) for line in entry.lines)
                self._entry([self._title(entry, entry.place, entry.url, said)], ())
            else:
                self._entry([self._title(entry, entry.place, entry.url)], entry.lines)

    def _entry(self, top: list[Paragraph], lines: tuple[CvText, ...]) -> None:
        points = [self._word.add_paragraph(line.text, style="List Bullet") for line in lines]
        paragraphs = top + points
        # The title of a job doesn't stay behind on the page before it.
        for paragraph in paragraphs[:-1][:2]:
            paragraph.paragraph_format.keep_with_next = True
        paragraphs[-1].paragraph_format.space_after = self._air(6)

    def _title(
        self, entry: CvEntry, place: str = "", url: str | None = None, said: str = ""
    ) -> Paragraph:
        top = self._word.add_paragraph()
        top.paragraph_format.tab_stops.add_tab_stop(self._width, WD_TAB_ALIGNMENT.RIGHT)
        top.add_run(entry.title).bold = True
        if place:
            top.add_run(f", {place}")
        if url:
            top.add_run(", ")
            _make_link(top, top.add_run(bare(url)), url)
        # What takes more than a line can't have its dates at the right edge.
        if said and entry.when:
            top.add_run(f" ({entry.when})").font.color.rgb = self._quiet
        elif entry.when:
            top.add_run(f"\t{entry.when}").font.color.rgb = self._quiet
        if said:
            top.add_run(f": {said}")
        return top

    def _place(self, entry: CvEntry) -> list[Paragraph]:
        """The line below the title, if there's something to put in it."""
        if not entry.place and not entry.url:
            return []
        where = self._word.add_paragraph()
        if entry.place:
            run = where.add_run(entry.place)
            run.italic, run.font.color.rgb = self._design.style == "classic", self._quiet
        if entry.url:
            if entry.place:
                self._small(where, "  |  ")
            _make_link(where, self._small(where, bare(entry.url)), entry.url)
        return [where]

    # A letter

    def letter(self, paper: LetterPaper) -> None:
        self._word.add_heading(f"Application for {paper.job}", 1)
        to = self._word.add_paragraph()
        to.paragraph_format.tab_stops.add_tab_stop(self._width, WD_TAB_ALIGNMENT.RIGHT)
        to.add_run(paper.company).bold = True
        to.add_run(f"\t{paper.date}").font.color.rgb = self._quiet
        if paper.place:
            to = self._word.add_paragraph()
            to.add_run(paper.place).font.color.rgb = self._quiet
        to.paragraph_format.space_after = self._air(12)
        *text, end = paper.paragraphs or [[]]
        for lines in text:
            self._text(lines).paragraph_format.space_after = Pt(self._page.leading * 0.6)
        if self._design.signature and len(end) > 1:
            self._text(end[:-1]).paragraph_format.space_after = Cm(1.2)
            end = end[-1:]
        self._text(end)

    def _text(self, lines: list[str]) -> Paragraph:
        paragraph = self._word.add_paragraph()
        # Word stretches a line that ends in a break, like "Kind regards,", to the full width.
        if self._design.justified and len(lines) == 1:
            paragraph.alignment = WD_PARAGRAPH_ALIGNMENT.JUSTIFY
        for index, line in enumerate(lines):
            if index:
                paragraph.add_run().add_break(WD_BREAK.LINE)
            paragraph.add_run(line)
        return paragraph


def _make_link(paragraph: Paragraph, run: Run, address: str) -> None:
    """The library can read links, but it can't write them."""
    link = OxmlElement("w:hyperlink")
    goes = paragraph.part.relate_to(address, RELATIONSHIP_TYPE.HYPERLINK, is_external=True)
    link.set(qn("r:id"), goes)
    link.append(run._r)
    paragraph._p.append(link)


def _add_line_under(properties: BaseOxmlElement, colour: RGBColor) -> None:
    borders, line = OxmlElement("w:pBdr"), OxmlElement("w:bottom")
    for name, value in (("val", "single"), ("sz", "4"), ("space", "1"), ("color", str(colour))):
        line.set(qn(f"w:{name}"), value)
    borders.append(line)
    properties.append(borders)
