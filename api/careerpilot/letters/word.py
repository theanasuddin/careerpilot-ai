"""A letter as a Word file, for forms that ask for one and for people who want a last look.

The web app's print page has the same parts in the same order, so change them together.
Import this where it's needed: python-docx takes a while to load.
"""

import re
from dataclasses import dataclass
from datetime import UTC, date, datetime
from io import BytesIO

from docx import Document
from docx.document import Document as WordFile
from docx.enum.text import WD_BREAK
from docx.opc.constants import RELATIONSHIP_TYPE
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor
from docx.text.paragraph import Paragraph

from careerpilot.db.models import Profile

FONT = "Calibri"
GREY = RGBColor(0x59, 0x59, 0x59)


@dataclass(frozen=True)
class Sender:
    """What stands at the top: a name, and how to reach the person."""

    name: str
    place: str
    phone: str
    email: str
    links: tuple[str, ...]


def sender_of(profile: Profile) -> Sender:
    return Sender(
        name=profile.full_name or "",
        place=", ".join(filter(None, [profile.city, profile.country])),
        phone=profile.phone or "",
        email=profile.email or "",
        links=tuple(profile.links),
    )


def letter_as_word(body: str, sender: Sender, *, job: str, company: str, on: date) -> bytes:
    document = new_document(sender, title=f"Cover letter, {job}, {company}")
    write_top(document, sender)
    document.add_paragraph(f"{on.day} {on:%B %Y}")
    to = document.add_paragraph(company)
    to.add_run().add_break(WD_BREAK.LINE)
    to.add_run(job).bold = True
    for paragraph in re.split(r"\n{2,}", body.strip()):
        written = document.add_paragraph()
        for index, line in enumerate(paragraph.split("\n")):
            if index:
                written.add_run().add_break(WD_BREAK.LINE)
            written.add_run(line)
    return saved(document)


# For the CV too


def new_document(sender: Sender, *, title: str) -> WordFile:
    """An empty A4 page. The library's own template is an American one with its name in it."""
    document = Document()
    page = document.sections[0]
    page.page_width, page.page_height = Cm(21), Cm(29.7)
    page.left_margin = page.right_margin = Cm(2.4)
    page.top_margin = page.bottom_margin = Cm(2)
    normal = document.styles["Normal"]
    normal.font.name, normal.font.size = FONT, Pt(11)  # type: ignore[attr-defined]
    normal.paragraph_format.space_after = Pt(8)  # type: ignore[attr-defined]
    normal.paragraph_format.line_spacing = 1.15  # type: ignore[attr-defined]
    for language in document.styles.element.iter(qn("w:lang")):
        language.set(qn("w:val"), "en-GB")
    about, now = document.core_properties, datetime.now(UTC)
    about.author = about.last_modified_by = sender.name
    about.title, about.comments = title, ""
    about.created = about.modified = now
    return document


def write_top(document: WordFile, sender: Sender) -> None:
    write_name(document, sender)
    write_contact(document, sender).paragraph_format.space_after = Pt(20)


def write_name(document: WordFile, sender: Sender) -> None:
    if sender.name:
        name = document.add_paragraph()
        name.paragraph_format.space_after = Pt(2)
        run = name.add_run(sender.name)
        run.bold, run.font.size = True, Pt(18)


def write_contact(document: WordFile, sender: Sender) -> Paragraph:
    contact = document.add_paragraph()
    parts = [(sender.place, ""), (sender.phone, "")]
    parts += [(sender.email, f"mailto:{sender.email}")]
    parts += [(bare(link), link) for link in sender.links]
    for index, (text, link) in enumerate((text, link) for text, link in parts if text):
        if index:
            in_grey(contact, "  |  ")
        if link:
            add_link(contact, text, link)
        else:
            in_grey(contact, text)
    return contact


def saved(document: WordFile) -> bytes:
    file = BytesIO()
    document.save(file)
    return file.getvalue()


def bare(link: str) -> str:
    """A web address the way people write it: "github.com/mira"."""
    return re.sub(r"^https?://(?:www\.)?|/$", "", link, flags=re.IGNORECASE)


def in_grey(paragraph: Paragraph, text: str) -> None:
    run = paragraph.add_run(text)
    run.font.size, run.font.color.rgb = Pt(9.5), GREY


def add_link(paragraph: Paragraph, text: str, address: str) -> None:
    """The library can read links, but it can't write them."""
    link = OxmlElement("w:hyperlink")
    link.set(
        qn("r:id"), paragraph.part.relate_to(address, RELATIONSHIP_TYPE.HYPERLINK, is_external=True)
    )
    in_grey(paragraph, text)
    link.append(paragraph.runs[-1]._r)
    paragraph._p.append(link)
