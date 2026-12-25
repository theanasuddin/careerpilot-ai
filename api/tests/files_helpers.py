"""Files with a made-up ad in them, the way people have them."""

import io
from email.message import EmailMessage
from pathlib import Path

import docx
import pypdfium2 as pdfium

from tests.ads_helpers import AD, COMPANY, TITLE

FOLDER = Path(__file__).parent / "fixtures" / "ads"
# A picture for the tests, which nobody looks at.
PNG = b"\x89PNG\r\n\x1a\n" + b"\0" * 40
JPEG = b"\xff\xd8\xff\xe0" + b"\0" * 40


def printed(name: str) -> bytes:
    """The ad printed from Chrome in different looks."""
    return (FOLDER / f"{name}.pdf").read_bytes()


def scan_of(pdf: bytes) -> bytes:
    """The same pages as a scanner makes them: nothing but pictures."""
    out = io.BytesIO()
    with pdfium.PdfDocument(pdf) as document, pdfium.PdfDocument.new() as scan:
        for page in document:
            width, height = page.get_size()
            picture = pdfium.PdfImage.new(scan)
            picture.set_bitmap(page.render(scale=2))
            picture.set_matrix(pdfium.PdfMatrix().scale(width, height))
            sheet = scan.new_page(width, height)
            sheet.insert_obj(picture)
            sheet.gen_content()
        scan.save(out)
    return out.getvalue()


def word_file() -> bytes:
    """With Word's own headings, one that somebody made bold by hand, and a list."""
    file = docx.Document()
    file.add_heading(TITLE, 0)
    file.add_paragraph(f"{COMPANY}, Tampere")
    file.add_paragraph(
        "Kaarnavene Labs builds software that small harbours use to run their berths and guests."
    )
    file.add_heading("What you'll do", 1)
    file.add_paragraph("Design and build services in Python", style="List Bullet")
    file.add_paragraph("Look after them in production", style="List Bullet")
    file.add_paragraph().add_run("What we're looking for").bold = True
    file.add_paragraph("\u2022 At least three years of backend development")
    file.add_paragraph("Send your application by 17 January 2027.")
    out = io.BytesIO()
    file.save(out)
    return out.getvalue()


def web_archive(page: str, url: str) -> bytes:
    """What Chrome makes of "Webpage, Single File"."""
    message = EmailMessage()
    message["From"] = "<Saved by Blink>"
    message["Snapshot-Content-Location"] = url
    message["Subject"] = TITLE
    message.set_content(page, subtype="html", cte="quoted-printable")
    message.add_related(b"\xff\xd8\xff", "image", "jpeg")
    return message.as_bytes()


def email(html: str | None = AD, text: str | None = None) -> bytes:
    message = EmailMessage()
    message["From"] = "Neea Turunen <neea@example.com>"
    message["Subject"] = TITLE
    message["MIME-Version"] = "1.0"
    if text is not None:
        message.set_content(text)
    if html is not None and text is not None:
        message.add_alternative(html, subtype="html")
    elif html is not None:
        message.set_content(html, subtype="html")
    message.add_attachment(b"%PDF-1.7", maintype="application", subtype="pdf", filename="ad.pdf")
    return message.as_bytes()
