"""Files with a made-up ad in them, the way people have them."""

import ctypes
import io
from email.message import EmailMessage
from pathlib import Path
from random import Random

import docx
import pypdfium2 as pdfium
import pypdfium2.raw as raw
from PIL import Image, ImageChops, ImageFilter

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


def pdf_with(*pages: str, turned: int = 0) -> bytes:
    """A PDF with these lines on each page, or turned by so many degrees."""
    out = io.BytesIO()
    with pdfium.PdfDocument.new() as document:
        for text in pages:
            sheet = document.new_page(595, 842)
            for number, line in enumerate(text.split("\n")):
                words = raw.FPDFPageObj_NewTextObj(document, b"Helvetica", 11)
                units = [*memoryview((line + "\0").encode("utf-16-le")).cast("H")]
                raw.FPDFText_SetText(words, (ctypes.c_ushort * len(units))(*units))
                raw.FPDFPageObj_Transform(words, 1, 0, 0, 1, 60, 770 - number * 16)
                raw.FPDFPage_InsertObject(sheet.raw, words)
            sheet.gen_content()
            sheet.set_rotation(turned)
            sheet.close()
        document.save(out)
    return out.getvalue()


def snapshot_of(pdf: bytes, *, lies: int = 0) -> bytes:
    """The first page photographed on a table: not quite straight, with a shadow, a little out of
    focus and full of grain. `lies` turns it by so many degrees, and nothing says so."""
    with pdfium.PdfDocument(pdf) as document:
        page = document[0].render(scale=3).to_pil().convert("L")
    wide, high = page.size
    table = Image.new("L", (wide + 200, high + 200), 95)
    table.paste(page, (100, 100))
    size = table.size
    shown = table.rotate(1.5, Image.Resampling.BICUBIC, fillcolor=95)
    shadow = ImageChops.invert(Image.linear_gradient("L").resize(size))
    shadow = Image.blend(shadow, Image.new("L", size, 255), 0.6)
    shown = ImageChops.multiply(shown, shadow).filter(ImageFilter.GaussianBlur(1))
    # The same grain every time, or a test fails once in a blue moon.
    grain = Image.frombytes("L", size, Random(7).randbytes(size[0] * size[1]))  # noqa: S311
    shown = ImageChops.add(shown, grain.point([each // 5 for each in range(256)]), 1, -25)
    out = io.BytesIO()
    shown.rotate(lies, expand=True).save(out, "JPEG", quality=85)
    return out.getvalue()


def photo_of(pdf: bytes, *, turned: bool = False) -> bytes:
    """The first page as a phone sees it, which holds it sideways and says so."""
    with pdfium.PdfDocument(pdf) as document:
        shown = document[0].render(scale=2).to_pil().convert("RGB")
    exif = Image.Exif()
    # Who made it, and where: 61.5 degrees north
    exif[0x010F] = "Kelohonka Phone"
    exif.get_ifd(0x8825)[1] = "N"
    if turned:
        shown = shown.transpose(Image.Transpose.ROTATE_90)
        exif[0x0112] = 6
    out = io.BytesIO()
    shown.save(out, "JPEG", exif=exif)
    return out.getvalue()
