"""Getting the text and links out of a PDF or Word file.

The result is plain lines in reading order, with one kind of bullet and words that were
split at the end of a line put back together. Nothing here interprets the CV.
"""

import ctypes
import io
import re
import threading
import zipfile
import zlib
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field, replace
from typing import Any, Literal
from xml.etree.ElementTree import Element, ParseError

import pypdfium2 as pdfium
import pypdfium2.raw as pdfium_c
from defusedxml import DefusedXmlException
from defusedxml.ElementTree import fromstring

FileKind = Literal["pdf", "docx"]

MIME_TYPES: dict[FileKind, str] = {
    "pdf": "application/pdf",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
}
MAX_PAGES = 10
MAX_CHARACTERS = 60_000
# A CV with less text than this is a scan or an empty page.
MIN_LETTERS = 150
# Unpacked size of the largest part of a Word file we'll read.
MAX_XML_BYTES = 20_000_000

BULLET = "\u2022"
LONGEST_HEADING = 130


class UnreadableFile(Exception):
    """The file can't be read. The message is shown to people, so it says what to do."""


@dataclass(frozen=True)
class Link:
    # The words the link sits on: "GitHub", or the address itself.
    text: str
    url: str


@dataclass(frozen=True)
class Extracted:
    kind: FileKind
    text: str
    pages: int | None = None
    links: list[Link] = field(default_factory=list)

    @property
    def mime_type(self) -> str:
        return MIME_TYPES[self.kind]


def extract(data: bytes) -> Extracted:
    """Read a CV. The file's first bytes decide what it is, not its name."""
    kind = _kind_of(data)
    result = read_pdf(data) if kind == "pdf" else _read_docx(data)
    result = replace(result, text=_FOOT.sub("\n", result.text).strip())
    if sum(char.isalpha() for char in result.text) < MIN_LETTERS:
        raise UnreadableFile(
            "We found almost no text in this file, so it's probably a scan or a picture. "
            "Export your CV as a PDF from the program you wrote it in, then upload that."
        )
    return result


def _kind_of(data: bytes) -> FileKind:
    if b"%PDF-" in data[:1024]:
        return "pdf"
    if is_word(data):
        return "docx"
    if data.startswith((b"\xd0\xcf\x11\xe0", b"{\\rtf")):
        raise UnreadableFile(
            "This is an older Word format. Save it as .docx or PDF and upload that."
        )
    raise UnreadableFile("We can read PDF and Word (.docx) files. Save your CV as one of those.")


# What Python says of files that got cut off or changed on their way.
_BROKEN = (
    zipfile.BadZipFile, zlib.error, ParseError, DefusedXmlException, KeyError, RuntimeError,
    ValueError, EOFError, OSError,
)  # fmt: skip


def is_word(data: bytes) -> bool:
    if not data.startswith(b"PK\x03\x04"):
        return False
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            return "word/document.xml" in archive.namelist()
    except _BROKEN as exc:
        raise UnreadableFile(
            "This Word file is damaged. Open it, save it again and upload the new copy."
        ) from exc


# PDF

# PDFium keeps global state, so only one thread may use it at a time.
pdfium_lock = threading.Lock()


@contextmanager
def opened_pdf(data: bytes) -> Iterator[Any]:
    """A PDF as PDFium has it, with PDFium's own errors in words for people."""
    with pdfium_lock:
        try:
            document = pdfium.PdfDocument(data)
        except pdfium.PdfiumError as exc:
            if "password" in str(exc).lower():
                raise UnreadableFile(
                    "This PDF is locked with a password. Save a copy without one and upload that."
                ) from exc
            raise UnreadableFile(
                "We couldn't open this PDF. It may be damaged. Export it again and upload that."
            ) from exc
        try:
            yield document
        except pdfium.PdfiumError as exc:
            raise UnreadableFile(
                "We couldn't read a page of this PDF. Export it again and upload that."
            ) from exc
        finally:
            document.close()


def made_with_tex(document: Any) -> bool:
    return "tex" in document.get_metadata_dict().get("Producer", "").lower()


def read_pdf(data: bytes) -> Extracted:
    """However little there is in it."""
    texts: list[str] = []
    links: list[Link] = []
    with opened_pdf(data) as document:
        with_tex = made_with_tex(document)
        pages = len(document)
        for index in range(min(pages, MAX_PAGES)):
            page = document[index]
            text_page = page.get_textpage()
            texts.append(text_page.get_text_bounded())
            links.extend(_pdf_links(document, page, text_page))
            text_page.close()
            page.close()
    text = "\n".join(texts)
    if is_garbled(text):
        raise UnreadableFile(
            "The fonts in this PDF hide its text from us. Export your CV again, or upload "
            "the Word file."
        )
    return Extracted("pdf", clean_text(text, with_tex=with_tex), pages, _distinct(links))


def _pdf_links(document: Any, page: Any, text_page: Any) -> Iterator[Link]:
    """Links drawn on the page, such as the word "GitHub" pointing to a profile."""
    position = ctypes.c_int(0)
    link = pdfium_c.FPDF_LINK()
    while pdfium_c.FPDFLink_Enumerate(page, ctypes.byref(position), ctypes.byref(link)):
        action = pdfium_c.FPDFLink_GetAction(link)
        size = pdfium_c.FPDFAction_GetURIPath(document, action, None, 0) if action else 0
        if not size:
            continue
        buffer = ctypes.create_string_buffer(size)
        pdfium_c.FPDFAction_GetURIPath(document, action, buffer, size)
        box = pdfium_c.FS_RECTF()
        words = ""
        if pdfium_c.FPDFLink_GetAnnotRect(link, ctypes.byref(box)):
            words = text_page.get_text_bounded(box.left, box.bottom, box.right, box.top)
        yield Link(" ".join(words.split()), buffer.value.decode("utf-8", "replace").strip())


def is_garbled(text: str) -> bool:
    """Fonts without a character map come out as symbols or replacement characters."""
    visible = [char for char in text if not char.isspace()]
    if len(visible) < MIN_LETTERS:
        return False
    odd = sum(char == "\ufffd" or "\ue000" <= char <= "\uf8ff" or char < " " for char in visible)
    letters = sum(char.isalpha() for char in visible)
    return odd > len(visible) * 0.2 or letters < len(visible) * 0.4


# Word

_W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
_R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
_MC = "{http://schemas.openxmlformats.org/markup-compatibility/2006}"
_RELATIONSHIP = "{http://schemas.openxmlformats.org/package/2006/relationships}Relationship"
# Old copies of a drawing, and text that a tracked change moved away.
_SKIPPED = {f"{_MC}Fallback", f"{_W}moveFrom", f"{_W}del"}


def _read_docx(data: bytes) -> Extracted:
    *headers, body = _word_parts(data)
    lines = [line for part in headers for line in part.lines if line]
    links = [link for part in (*headers, body) for link in part.links]
    return Extracted("docx", clean_text("\n".join([*lines, *body.lines])), None, _distinct(links))


def read_word_lines(data: bytes) -> list[tuple[str, bool]]:
    """The lines of a Word file, without the ones at the top of each page, and whether each is a
    heading."""
    body = _word_parts(data)[-1]
    return [(line, index in body.headings) for index, line in enumerate(body.lines)]


def _word_parts(data: bytes) -> "list[_WordPart]":
    """Contact details are often in the page header, so headers come first. The last one is the
    text itself."""
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            headers = sorted(
                name for name in archive.namelist() if re.fullmatch(r"word/header\d*\.xml", name)
            )
            styles = _read_styles(archive)
            parts: list[_WordPart] = []
            for name in [*headers, "word/document.xml"]:
                part = _WordPart(_targets(archive, name), styles)
                part.read(fromstring(_unpack(archive, name)))
                parts.append(part)
            return parts
    except _BROKEN as exc:
        raise UnreadableFile(
            "We couldn't open this Word file. Save it again, or export it as a PDF."
        ) from exc


def _unpack(archive: zipfile.ZipFile, name: str) -> bytes:
    with archive.open(name) as part:
        content = part.read(MAX_XML_BYTES + 1)
    if len(content) > MAX_XML_BYTES:
        raise UnreadableFile("This Word file is too large to read. Export it as a PDF.")
    return content


def _targets(archive: zipfile.ZipFile, name: str) -> dict[str, str]:
    """The addresses behind a part's links, by relationship ID."""
    folder, _, file = name.rpartition("/")
    path = f"{folder}/_rels/{file}.rels"
    if path not in archive.namelist():
        return {}
    return {
        entry.get("Id", ""): entry.get("Target", "")
        for entry in fromstring(_unpack(archive, path)).iter(_RELATIONSHIP)
        if entry.get("TargetMode") == "External"
    }


@dataclass(frozen=True)
class _Styles:
    # Those that put a bullet or number in front, such as "List Bullet".
    lists: frozenset[str] = frozenset()
    headings: frozenset[str] = frozenset()


def _read_styles(archive: zipfile.ZipFile) -> _Styles:
    path = "word/styles.xml"
    if path not in archive.namelist():
        return _Styles()
    styles = {
        style.get(f"{_W}styleId", ""): style
        for style in fromstring(_unpack(archive, path)).iter(f"{_W}style")
    }

    def is_list(name: str, depth: int = 0) -> bool:
        style = styles.get(name)
        if style is None or depth > 10 or style.find(f"{_W}pPr/{_W}outlineLvl") is not None:
            return False
        if (listed := _in_list(style)) is not None:
            return listed
        parent = style.find(f"{_W}basedOn")
        return parent is not None and is_list(parent.get(f"{_W}val", ""), depth + 1)

    def is_heading(name: str, depth: int = 0) -> bool:
        style = styles.get(name)
        if style is None or depth > 10:
            return False
        called = style.find(f"{_W}name")
        # Word writes these names in English, whatever language it speaks to its user.
        if called is not None and re.match(
            r"(?:heading \d|title$)", called.get(f"{_W}val", "").lower()
        ):
            return True
        if style.find(f"{_W}pPr/{_W}outlineLvl") is not None:
            return True
        parent = style.find(f"{_W}basedOn")
        return parent is not None and is_heading(parent.get(f"{_W}val", ""), depth + 1)

    return _Styles(frozenset(filter(is_list, styles)), frozenset(filter(is_heading, styles)))


def _is_bold(paragraph: Element) -> bool:
    """Every word of it, as in a heading that somebody made by hand."""
    runs = [run for run in paragraph.iter(f"{_W}r") if (run.findtext(f"{_W}t") or "").strip()]
    marks = [run.find(f"{_W}rPr/{_W}b") for run in runs]
    return bool(runs) and all(
        mark is not None and mark.get(f"{_W}val") not in ("0", "false") for mark in marks
    )


def _in_list(element: Element) -> bool | None:
    """Whether a paragraph or style is part of a list. None when it doesn't say."""
    numbering = element.find(f"{_W}pPr/{_W}numPr")
    if numbering is None:
        return None
    number = numbering.find(f"{_W}numId")
    return number is None or number.get(f"{_W}val") != "0"


class _WordPart:
    """Walks one part of a Word file and collects its paragraphs, tables and text boxes."""

    def __init__(self, targets: dict[str, str], styles: _Styles) -> None:
        self.targets = targets
        self.styles = styles
        self.lines: list[str] = []
        # Which of the lines are headings.
        self.headings: set[int] = set()
        self.links: list[Link] = []

    def read(self, element: Element) -> None:
        for child in element:
            if child.tag in _SKIPPED:
                continue
            if child.tag == f"{_W}p":
                self._paragraph(child)
            else:
                self.read(child)

    def _paragraph(self, paragraph: Element) -> None:
        text: list[str] = []
        boxes: list[Element] = []
        self._runs(paragraph, text, boxes)
        for box in boxes:
            self.read(box)
        line = "".join(text)
        named = paragraph.find(f"{_W}pPr/{_W}pStyle")
        style = "" if named is None else named.get(f"{_W}val", "")
        listed = _in_list(paragraph)
        if listed is None:
            listed = style in self.styles.lists
        if line.strip() and listed:
            line = f"{BULLET} {line}"
        elif 0 < len(line.strip()) <= LONGEST_HEADING and (
            style in self.styles.headings
            or (_is_bold(paragraph) and not line.rstrip().endswith((".", ",")))
        ):
            self.headings.add(len(self.lines))
        self.lines.extend(line.split("\n"))

    def _runs(self, element: Element, text: list[str], boxes: list[Element]) -> None:
        for child in element:
            tag = child.tag
            if tag in _SKIPPED:
                continue
            if tag == f"{_W}t":
                text.append(child.text or "")
            elif tag == f"{_W}tab":
                text.append("\t")
            elif tag in (f"{_W}br", f"{_W}cr"):
                text.append("\n")
            elif tag == f"{_W}noBreakHyphen":
                text.append("-")
            elif tag == f"{_W}txbxContent":
                boxes.append(child)
            elif tag == f"{_W}hyperlink":
                words: list[str] = []
                self._runs(child, words, boxes)
                text.extend(words)
                if url := self.targets.get(child.get(f"{_R}id", "")):
                    self.links.append(Link(" ".join("".join(words).split()), url))
            elif tag != f"{_W}pPr":
                self._runs(child, text, boxes)


# Both

_LIGATURES = str.maketrans(
    {
        "\ufb00": "ff",
        "\ufb01": "fi",
        "\ufb02": "fl",
        "\ufb03": "ffi",
        "\ufb04": "ffl",
        "\ufb05": "st",
        "\ufb06": "st",
        "\u00ad": None,  # soft hyphen
        "\u200b": None,
        "\u200c": None,
        "\u200d": None,
        "\u2060": None,
        "\ufeff": None,
        "\x00": None,
    }
)
BULLET_AT_START = re.compile(
    r"^[ \t]*[\u2022\u25e6\u25aa\u25ab\u2023\u2043\u25cf\u25cb\u25a0\u25a1\u27a2\u27a4\u25ba"
    r"\u25b6\u2713\u2714\u2756\u00b7\u2219\uf0a7\uf0a8\uf0b7\uf0d8\uf076\uf0fc][ \t]*"
)
_ICONS = re.compile("[\ue000-\uf8ff]")
# "Page 1 of 3", as LinkedIn writes at the bottom of its PDFs, or "1/3". "03/21" is a date.
_PAGE = r"(?:page|sivu|sida|side|seite)\s+\d+"
_OF = r"\s*(?:/|of|av|af|von)\s*\d+"
PAGE_NUMBER = re.compile(rf"{_PAGE}(?:{_OF})?|[1-9]\s*/\s*[1-9]", re.IGNORECASE)
# "Mira Lind, page 2 of 2", as our own PDFs have it
_FOOT = re.compile(
    rf"(?<!\n)\n*+^[^\d,|\n]{{2,60}}[,|]\s*{_PAGE}{_OF}$\n*+", re.IGNORECASE | re.MULTILINE
)
_SPACED_LETTERS = re.compile(r"^(?:\w ){3,}\w$")
# How PDFium marks a hyphen at the end of a line, after joining the two halves.
_LINE_END_HYPHEN = re.compile("(?<!\\w)(\\w++)[\ufffe\x02](\\w+)")
# The first half of words that keep their hyphen when TeX breaks the line there.
_KEEPS_HYPHEN = re.compile(
    r"^(?:\d+|(?-i:[A-Z]+)|all|back|best|clean|closed|cloud|co|cost|cross|custom|data|decision|deep|"
    r"distributed|domain|e|edge|end|event|ex|fact|fault|fine|first|five|follow|four|front|full|"
    r"fully|general|good|hand|hands|hard|high|in|industry|key|large|lead|light|long|low|machine|"
    r"market|mid|mission|model|multi|near|new|non|object|off|on|one|open|part|peer|post|pre|"
    r"problem|production|real|rule|second|self|semi|short|side|single|six|small|soft|state|"
    r"team|test|third|three|time|top|two|up|user|value|well|work|world)$",
    re.IGNORECASE,
)


def clean_text(text: str, *, with_tex: bool = False) -> str:
    text = whole_words(text.replace("\r\n", "\n").replace("\r", "\n"), with_tex=with_tex)
    lines: list[str] = []
    bullet = False
    for raw in text.split("\n"):
        line = tidy_line(BULLET_AT_START.sub(f"{BULLET} ", raw))
        if line == BULLET:
            # Some PDFs give the bullet a line of its own, above its text.
            bullet = True
            continue
        if PAGE_NUMBER.fullmatch(line):
            continue
        if line and bullet:
            line = line if line.startswith(BULLET) else f"{BULLET} {line}"
            bullet = False
        # One blank line at most, and none at the start.
        if line or (lines and lines[-1]):
            lines.append(line)
    return "\n".join(lines).strip()[:MAX_CHARACTERS]


def tidy_line(line: str) -> str:
    """Without icons, and with "S K I L L S" as a word."""
    line = " ".join(_ICONS.sub(" ", line).split())
    return line.replace(" ", "") if _SPACED_LETTERS.match(line) else line


def whole_words(text: str, *, with_tex: bool = False) -> str:
    """Without what a file does to single words: letters that are drawn as one, and words that
    are split at the end of a line. Only TeX splits words by itself. Elsewhere a hyphen at a
    line's end is a real one."""
    text = text.translate(_LIGATURES)

    def join(match: re.Match[str]) -> str:
        first, second = match.groups()
        whole, hyphenated = first + second, f"{first}-{second}"
        elsewhere = text.lower()
        if hyphenated.lower() in elsewhere:
            return hyphenated
        if whole.lower() in elsewhere:
            return whole
        return whole if with_tex and not _KEEPS_HYPHEN.match(first) else hyphenated

    return _LINE_END_HYPHEN.sub(join, text)


def _distinct(links: list[Link]) -> list[Link]:
    return list(dict.fromkeys(link for link in links if link.url))
