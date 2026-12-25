"""Ads in files: what a file is, the headings and lists in it, and scans."""

import struct
import zipfile
import zlib
from io import BytesIO
from itertools import pairwise

import pypdfium2 as pdfium
import pytest

from landswell.ads.files import Drawn, SavedPage, Written, open_files
from landswell.ads.look import ad_in_text
from landswell.ads.pictures import as_text
from landswell.documents.extract import UnreadableFile, tidy_line
from landswell.documents.parts import (
    Part,
    _as_line,
    _Letters,
    _Line,
    as_html,
    parts_of_docx,
    parts_of_pdf,
)
from landswell.documents.scans import MOST_DOTS, scanned
from landswell.sources.text import html_to_text
from tests.ads_helpers import AD, COMPANY, TITLE, TODAY, URL, page
from tests.cv_helpers import cv
from tests.files_helpers import JPEG, PNG, email, printed, scan_of, web_archive, word_file

TEXT = html_to_text(AD)


def text_in(data: bytes) -> Written:
    opened = open_files([data])
    assert isinstance(opened, Written)
    return opened


# PDF


@pytest.mark.parametrize("name", ["printed", "two_columns", "bold_headings"])
def test_a_printed_ad_keeps_its_headings_and_lists(name: str) -> None:
    parts = parts_of_pdf(printed(name)).parts

    assert parts[0] == Part("heading", TITLE)
    assert [part.text for part in parts if part.kind == "heading"][1:3] == [
        "What you'll do", "What we're looking for",
    ]  # fmt: skip
    items = [part.text for part in parts if part.kind == "item"]
    # It goes over two lines on the page.
    assert items[0] == (
        "Design and build services in Python and PostgreSQL that hundreds of harbours depend on "
        "every summer day, from Hanko to Kemi"
    )
    assert "Finnish is a plus, not a must" in items
    paragraphs = [part.text for part in parts if part.kind == "text"]
    assert any(
        text.startswith("The salary is") and text.endswith("from you after five.")
        for text in paragraphs
    )


def test_what_a_browser_prints_around_a_page_is_no_part_of_it() -> None:
    found = parts_of_pdf(printed("printed"))

    assert found.url == URL
    said = " ".join(part.text for part in found.parts)
    assert "12/25/26" not in said and URL not in said and "1/2" not in said


def test_all_of_an_ad_comes_out_of_a_pdf() -> None:
    opened = text_in(printed("printed"))
    look = ad_in_text(opened.text, TODAY, html=opened.html)

    assert (look.ad.title, opened.url) == (TITLE, URL)
    assert str(look.ad.salary) == "€4,500 to €5,800 a month"
    assert "<h3>What we offer</h3>" in look.ad.html
    assert look.ad.html.count("<li>") == 34
    assert [contact.name for contact in look.ad.contacts] == ["Neea Turunen"]


def test_a_locked_pdf_says_what_to_do() -> None:
    with pytest.raises(UnreadableFile, match="password"):
        open_files([cv("locked.pdf")])


# Scans


def size_of(picture: bytes) -> tuple[int, int]:
    return struct.unpack(">II", picture[16:24])


def test_a_scan_becomes_pictures_that_a_model_sees_sharply() -> None:
    opened = open_files([scan_of(printed("two_columns"))])

    assert isinstance(opened, Drawn)
    sizes = [size_of(picture.data) for picture in opened.pictures]
    assert {picture.mime_type for picture in opened.pictures} == {"image/png"}
    # An A4 page, 1240 dots wide, in pieces.
    assert len(sizes) == 3
    assert all(width == 1240 and width * height <= MOST_DOTS for width, height in sizes)
    assert max(len(picture.data) for picture in opened.pictures) < 300_000


def rows_of(picture: bytes) -> list[bytes]:
    """The shades of a picture that we've made ourselves, row by row."""
    width, _ = size_of(picture)
    start = picture.index(b"IDAT") + 4
    dots = zlib.decompress(picture[start : picture.index(b"IEND")])
    return [dots[at + 1 : at + 1 + width] for at in range(0, len(dots), width + 1)]


def test_the_pieces_overlap_and_empty_ones_are_left_out() -> None:
    with pdfium.PdfDocument.new() as document:
        document.new_page(595, 842)
        out = BytesIO()
        document.save(out)
    assert scanned(out.getvalue()) == []
    with pytest.raises(UnreadableFile, match="nothing on the first pages"):
        open_files([out.getvalue()])

    pieces = [rows_of(piece.data) for piece in scanned(printed("printed"))]
    # Four on the first page. The second page is empty from the middle on.
    assert len(pieces) == 6
    for before, after in pairwise(pieces[:4]):
        assert before[-60:] == after[:60]


def test_an_endless_page_does_not_fill_the_memory() -> None:
    with pdfium.PdfDocument.new() as document:
        document.new_page(100, 14_000)
        out = BytesIO()
        document.save(out)
    assert scanned(out.getvalue()) == []


# Word


def test_a_word_file_keeps_its_headings_and_lists() -> None:
    parts = parts_of_docx(word_file()).parts

    assert [part.text for part in parts if part.kind == "heading"] == [
        TITLE, "What you'll do", "What we're looking for",
    ]  # fmt: skip
    assert [part.text for part in parts if part.kind == "item"] == [
        "Design and build services in Python",
        "Look after them in production",
        "At least three years of backend development",
    ]
    look = ad_in_text(html_to_text(as_html(parts)), TODAY, html=as_html(parts))
    assert (look.ad.title, look.ad.location) == (TITLE, "Tampere")


def test_emojis_come_out_whole() -> None:
    # PDFs have them in two halves.
    assert _as_line(_Letters("\ud83d\ude80 Go \ud83d", [(0, 9)], 1, 9, [11], [False])) == _Line(
        "\U0001f680 Go \ufffd", 0, 9, 1, 11, False, 9
    )


def test_letters_with_spaces_between_them_are_a_word() -> None:
    assert tidy_line("C O N T A C T") == "CONTACT"
    assert tidy_line("a b c") == "a b c"


# Web pages and emails


def test_a_saved_page_has_its_address() -> None:
    saved = f"<!DOCTYPE html>\n<!-- saved from url=(0052){URL} -->\n{page(AD)[15:]}"
    opened = open_files([saved.encode()])
    assert isinstance(opened, SavedPage) and opened.url == URL

    head = f'<link rel="canonical" href="{URL}">'
    opened = open_files([page(AD, head=head).encode()])
    assert isinstance(opened, SavedPage) and opened.url == URL

    # Without one, or with one that isn't an address, it's a text like any other.
    head = '<link rel="canonical" href="http://[jobs"><meta property="og:url" content="/ad/1">'
    assert "three years of experience" in text_in(page(AD, head=head).encode()).text
    assert "three years of experience" in text_in(page(AD, around=False).encode()).text


def test_a_page_in_one_file_has_its_address() -> None:
    opened = open_files([web_archive(page(f"<h1>{TITLE}</h1>{AD}"), URL)])

    assert isinstance(opened, SavedPage)
    assert (opened.url, opened.charset) == (URL, "utf-8")
    assert "€4,500".encode() in opened.content


def test_an_ad_in_an_email() -> None:
    assert "<h3>What you'll do</h3>" in (text_in(email()).html or "")
    # The formatted one says more than the plain one.
    assert "three years" in text_in(email(AD, "Open this email in your browser.")).text
    assert text_in(email(None, TEXT)).text.strip() == TEXT
    with pytest.raises(UnreadableFile, match="no text in this email"):
        open_files([email(None, None)])


# Text, and what isn't


def test_plain_text_in_any_encoding() -> None:
    said = f"Kehittäjä, Tampere\n{TEXT}"
    for encoding in ("utf-8", "utf-8-sig", "utf-16", "cp1252"):
        assert text_in(said.encode(encoding)).text == said
    # It begins like the headers of an email.
    assert text_in(f"Title: {TITLE}\nCompany: {COMPANY}\n{TEXT}".encode()).text


def other_zip() -> bytes:
    out = BytesIO()
    with zipfile.ZipFile(out, "w") as archive:
        archive.writestr("xl/workbook.xml", "<workbook/>")
    return out.getvalue()


@pytest.mark.parametrize(
    ("data", "says"),
    [
        (b"", "empty"),
        (b"\0\0\0\x18ftypheic\0\0\0\0", "Take a screenshot"),
        (b"\xd0\xcf\x11\xe0" + b"\0" * 600, "older kind of file"),
        (rb"{\rtf1\ansi Backend Developer}", "older kind of file"),
        (b"PK\x03\x04 broken", "damaged"),
        (word_file()[:9_000], "damaged"),
        (word_file().replace(b"word/document.xml", b"word/document.xmI", 1), "couldn't open"),
        (other_zip(), "We can read PDF"),
        (bytes(range(256)) * 4, "We can read PDF"),
        (b"<!doctype html><html></html>", "empty"),
    ],
)
def test_other_files_say_what_to_do(data: bytes, says: str) -> None:
    with pytest.raises(UnreadableFile, match=says):
        open_files([data])


def test_only_pictures_come_together() -> None:
    opened = open_files([PNG, JPEG, b"RIFF\0\0\0\0WEBPVP8 "])

    assert isinstance(opened, Drawn)
    assert [picture.mime_type for picture in opened.pictures] == [
        "image/png", "image/jpeg", "image/webp",
    ]  # fmt: skip
    with pytest.raises(UnreadableFile, match="one file at a time"):
        open_files([PNG, printed("printed")])


# What a model says about a picture


def test_a_model_puts_things_around_a_text() -> None:
    long = "We build software for small harbours in Finland, and there are nine of us."
    said = f"```\n# {TITLE}\n**{COMPANY}**\n\n{long}\n{long}\n- Python\n- Python\n```"
    # Two pieces showed the same line.
    assert as_text(said) == f"{TITLE}\n{COMPANY}\n\n{long}\n- Python\n- Python"
    assert as_text("NO AD") is None
    assert as_text(' "NO AD." ') is None


def test_labels_above_the_ad_are_not_a_part_of_it() -> None:
    said = f"Job title: {TITLE}\nCompany: {COMPANY}\nLocation: Tampere\n\n{TITLE}\n\n{TEXT}"
    ad = ad_in_text(said, TODAY).ad

    assert (ad.title, ad.company, ad.location) == (TITLE, COMPANY, "Tampere")
    assert html_to_text(ad.html).startswith("Kaarnavene Labs builds software")
