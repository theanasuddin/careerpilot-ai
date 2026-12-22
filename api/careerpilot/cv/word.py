"""A CV as a Word file. One column with real headings and nothing in tables or text boxes, so
that the systems employers put CVs through can read it.

The web app's print page has the same parts in the same order, so change them together.
Import this where it's needed: python-docx takes a while to load.
"""

from docx.document import Document as WordFile
from docx.enum.text import WD_TAB_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.oxml.xmlchemy import BaseOxmlElement
from docx.shared import Pt, RGBColor

from careerpilot.cv.document import Cv, CvEntry
from careerpilot.letters.word import (
    FONT,
    GREY,
    Sender,
    add_link,
    bare,
    in_grey,
    new_document,
    saved,
    write_contact,
    write_name,
)


def cv_to_word(cv: Cv, sender: Sender) -> bytes:
    document = new_document(sender, title=f"CV, {sender.name}" if sender.name else "CV")
    _set_styles(document)
    write_name(document, sender)
    if cv.headline.text:
        headline = document.add_paragraph()
        headline.paragraph_format.space_after = Pt(2)
        headline.add_run(cv.headline.text).font.size = Pt(12)
    write_contact(document, sender).paragraph_format.space_after = Pt(8)
    for text in cv.summary.text.splitlines():
        if text.strip():
            document.add_paragraph(text.strip())
    if cv.skills:
        document.add_heading("Skills", 1)
        document.add_paragraph(", ".join(cv.skills))
    for section in cv.sections:
        document.add_heading(section.heading, 1)
        for entry in section.entries:
            _write_entry(document, entry)
    if cv.languages:
        document.add_heading("Languages", 1)
        document.add_paragraph(", ".join(cv.languages))
    return saved(document)


def _write_entry(document: WordFile, entry: CvEntry) -> None:
    top = document.add_paragraph()
    top.paragraph_format.space_after = Pt(1)
    top.paragraph_format.tab_stops.add_tab_stop(_width(document), WD_TAB_ALIGNMENT.RIGHT)
    top.add_run(entry.title).bold = True
    if entry.when:
        in_grey(top, f"\t{entry.when}")
    under = [top]
    if entry.place or entry.url:
        place = document.add_paragraph()
        place.paragraph_format.space_after = Pt(2)
        if entry.place:
            in_grey(place, entry.place)
        if entry.url:
            if entry.place:
                in_grey(place, "  |  ")
            add_link(place, bare(entry.url), entry.url)
        under.append(place)
    for line in entry.lines:
        point = document.add_paragraph(line.text, style="List Bullet")
        under.append(point)
    # The heading of a job doesn't stay behind on the page before it.
    for paragraph in under[:-1][:2]:
        paragraph.paragraph_format.keep_with_next = True
    under[-1].paragraph_format.space_after = Pt(8)


def _width(document: WordFile) -> int:
    page = document.sections[0]
    assert page.page_width and page.left_margin and page.right_margin
    return page.page_width - page.left_margin - page.right_margin


def _set_styles(document: WordFile) -> None:
    normal = document.styles["Normal"]
    normal.font.size = Pt(10.5)  # type: ignore[attr-defined]
    normal.paragraph_format.space_after = Pt(4)  # type: ignore[attr-defined]
    normal.paragraph_format.line_spacing = 1.1  # type: ignore[attr-defined]
    heading = document.styles["Heading 1"]
    font = heading.font  # type: ignore[attr-defined]
    font.name, font.size, font.bold = FONT, Pt(12), True
    font.color.rgb = RGBColor(0, 0, 0)
    # The template names a font of its own for headings, and Word takes that one first.
    fonts = heading.element.get_or_add_rPr().get_or_add_rFonts()
    for name in ("asciiTheme", "hAnsiTheme", "eastAsiaTheme", "cstheme"):
        fonts.attrib.pop(qn(f"w:{name}"), None)
    space = heading.paragraph_format  # type: ignore[attr-defined]
    space.space_before, space.space_after, space.keep_with_next = Pt(12), Pt(4), True
    _add_line_under(heading.element.get_or_add_pPr())
    bullet = document.styles["List Bullet"].paragraph_format  # type: ignore[attr-defined]
    bullet.space_after = Pt(2)


def _add_line_under(properties: BaseOxmlElement) -> None:
    borders, line = OxmlElement("w:pBdr"), OxmlElement("w:bottom")
    for name, value in (("val", "single"), ("sz", "4"), ("space", "2"), ("color", str(GREY))):
        line.set(qn(f"w:{name}"), value)
    borders.append(line)
    properties.append(borders)
