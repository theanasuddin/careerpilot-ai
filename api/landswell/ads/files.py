"""What a file is that someone gives us, and the ad in it.

The first bytes say what a file is, not its name. PDF and Word files become headings, paragraphs
and lists. A web page that somebody saved goes the way of any other page. Pictures, and scans in a
PDF, are for a model that can see (pictures.py).
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass
from email import message_from_bytes
from email.message import Message

from landswell.ads.look import decoded
from landswell.ads.tidy import is_endless, parse_html, pieces_of, pieces_to_html, text_of
from landswell.core.outside import CannotOpen, web_address
from landswell.documents.extract import MIN_LETTERS, UnreadableFile, is_garbled, is_word
from landswell.documents.parts import Parts, as_html, parts_of_docx, parts_of_pdf
from landswell.documents.scans import scanned
from landswell.llm.providers import Picture
from landswell.sources.text import html_to_text

# As many pieces of pictures as a model gets at once.
MOST_FILES = 12


@dataclass(frozen=True)
class Written:
    """An ad in words."""

    text: str
    html: str | None = None
    # Where the page is that somebody printed.
    url: str | None = None


@dataclass(frozen=True)
class SavedPage:
    content: bytes
    url: str
    charset: str | None = None

    @property
    def text(self) -> str:
        """All of it, whatever it's about."""
        page = parse_html(decoded(self.content, self.charset))
        return "" if page is None else html_to_text(pieces_to_html(pieces_of(page)))


@dataclass(frozen=True)
class Drawn:
    """An ad in pictures, from top to bottom."""

    pictures: list[Picture]


type Opened = Written | SavedPage | Drawn


class UnknownKind(UnreadableFile):
    """Nothing that we know how to open."""


def open_files(files: Sequence[bytes]) -> Opened:
    """One file, or several pictures of one ad. Raises UnreadableFile."""
    if not all(files):
        raise UnreadableFile("This file is empty.")
    pictures = [Picture(kind, data) for data in files if (kind := _picture_in(data))]
    if len(pictures) == len(files):
        return Drawn(pictures)
    if len(files) > 1:
        raise UnreadableFile("Add one file at a time. Only pictures can come together.")
    [data] = files
    if b"%PDF-" in data[:1024]:
        found = parts_of_pdf(data)
        text = _text_of(found)
        # Without words in it, or with fonts that hide them, it's as good as a picture.
        if is_garbled(text) or sum(map(str.isalpha, text)) < MIN_LETTERS:
            return Drawn(_with_something_on_it(scanned(data)))
        return Written(text, as_html(found.parts), found.url)
    if is_word(data):
        found = parts_of_docx(data)
        return Written(_text_of(found), as_html(found.parts))
    if message := _message_in(data):
        return message
    if _PAGE.match(data[:_BEGINNING]):
        return _page(data)
    if (typed := _typed(data)) is not None:
        return Written(typed)
    raise UnknownKind(_what_to_do(data))


def _text_of(found: Parts) -> str:
    return html_to_text(as_html(found.parts))


def _with_something_on_it(pictures: list[Picture]) -> list[Picture]:
    if not pictures:
        raise UnreadableFile("There's nothing on the first pages of this PDF.")
    return pictures


# Pictures

_PICTURES = ((b"\xff\xd8\xff", "image/jpeg"), (b"\x89PNG\r\n\x1a\n", "image/png"))
# What iPhones make of a photo.
_APPLES_PHOTO = re.compile(rb"^.{4}ftyp(?:hei|hev|mif|msf|avi)", re.DOTALL)


def _picture_in(data: bytes) -> str | None:
    if data.startswith(b"RIFF") and data[8:12] == b"WEBP":
        return "image/webp"
    return next((kind for start, kind in _PICTURES if data.startswith(start)), None)


def _what_to_do(data: bytes) -> str:
    if _APPLES_PHOTO.match(data):
        return "We can't open this kind of photo. Take a screenshot of it and add that."
    if data.startswith((b"\xd0\xcf\x11\xe0", b"{\\rtf")):
        return "This is an older kind of file from Office. Save it as .docx or PDF and add that."
    return "We can read PDF and Word files, pictures (JPEG, PNG) and saved web pages."


# Web pages and emails

_BEGINNING = 2_000
_PAGE = re.compile(rb"^(?:\xef\xbb\xbf)?\s*+<(?:!doctype\s+html|html|head|!--)", re.IGNORECASE)
# What Chrome writes at the top of a page when it saves it.
_SAVED_FROM = re.compile(rb"<!-- saved from url=\(\d{1,5}\)(https?://[^\s>]{4,2000}) -->")
_HEADERS = re.compile(rb"^(?:[A-Za-z][A-Za-z0-9-]{0,60}:[^\n]{0,2000}\n(?:[ \t][^\n]{0,2000}\n)*)+")
_ITS_ADDRESS = "//link[@rel='canonical']/@href | //meta[@property='og:url']/@content"


def _page(content: bytes, url: str | None = None, charset: str | None = None) -> Opened:
    saved_from = _SAVED_FROM.search(content[:_BEGINNING])
    url = url or (saved_from[1].decode("ascii", "ignore") if saved_from else None)
    page = parse_html(decoded(content, charset))
    if page is None or not text_of(page):
        raise UnreadableFile("This page is empty.")
    if is_endless(page):
        raise UnreadableFile("This page is too long for us. Copy the part you need and paste it.")
    for address in (url, *page.xpath(_ITS_ADDRESS)):
        if address and str(address).startswith("http") and (found := _checked(str(address))):
            return SavedPage(content, found, charset)
    html = pieces_to_html(pieces_of(page))
    return Written(html_to_text(html), html)


def _checked(address: str) -> str | None:
    try:
        return str(web_address(address))
    except CannotOpen:
        return None


def _message_in(data: bytes) -> Opened | None:
    """An email with an ad in it, or a web page that a browser saved as one file. That's an email
    as well."""
    headers = _HEADERS.match(data[:100_000])
    if headers is None or b"mime-version:" not in headers[0].lower():
        return None
    message: Message = message_from_bytes(data)
    found: dict[str, tuple[bytes, str | None]] = {}
    address = str(message["Snapshot-Content-Location"] or "")
    for part in message.walk():
        content = part.get_payload(decode=True)
        if isinstance(content, bytes) and content.strip():
            found.setdefault(part.get_content_type(), (content, part.get_content_charset()))
    if page := found.get("text/html"):
        content, charset = page
        if address.startswith("http"):
            return _page(content, address, charset)
        tree = parse_html(decoded(content, charset))
        if tree is not None and not is_endless(tree):
            html = pieces_to_html(pieces_of(tree))
            return Written(html_to_text(html), html)
    if plain := found.get("text/plain"):
        return Written(decoded(*plain))
    raise UnreadableFile("There's no text in this email. Copy what you see and paste it instead.")


# Plain text


def _typed(data: bytes) -> str | None:
    """What a file of plain text says, or None when it's something else."""
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        text = data.decode("utf-16", "replace")
    elif b"\0" in data or data.startswith(b"{\\rtf"):
        return None
    else:
        text = decoded(data)
    odd = sum(char < " " and char not in "\t\n\r\f" for char in text)
    return text if odd <= len(text) // 100 else None
