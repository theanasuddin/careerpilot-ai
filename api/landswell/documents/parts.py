"""The headings, paragraphs and lists in a PDF or a Word file.

A PDF only knows where each letter stands. So lines that fill their column belong together, larger
or bolder ones are headings, and what stands further in below a heading is a list. A Word file says
most of this by itself.
"""

import ctypes
import re
import statistics
from collections import Counter
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, field
from html import escape
from itertools import groupby, pairwise
from typing import Any, Literal

import pypdfium2.raw as pdfium_c

from landswell.documents.extract import (
    BULLET_AT_START,
    LONGEST_HEADING,
    MAX_PAGES,
    PAGE_NUMBER,
    made_with_tex,
    opened_pdf,
    read_word_lines,
    tidy_line,
    whole_words,
)

Kind = Literal["heading", "text", "item"]


@dataclass(frozen=True)
class Part:
    kind: Kind
    text: str


@dataclass(frozen=True)
class Parts:
    parts: list[Part]
    # Where the page that somebody printed is, when its foot says so.
    url: str | None = None


# Word


def parts_of_docx(data: bytes) -> Parts:
    parts: list[Part] = []
    for line, is_heading in read_word_lines(data):
        text = tidy_line(line)
        if BULLET_AT_START.match(text):
            parts.append(Part("item", BULLET_AT_START.sub("", text)))
        elif text:
            parts.append(Part("heading" if is_heading else "text", text))
    return Parts([part for part in parts if part.text])


# PDF

# An ad has a few thousand letters, and a file made to keep us busy has millions.
_MOST_LETTERS = 60_000
_MOST_LINES = 400
# At the end of a line in the middle of a word, PDFium writes one of these.
_BROKEN = "\x02\ufffe"
_TYPED_BULLET = re.compile(r"^(?:[-\u2013\u2014*]|\d{1,2}[.)])\s+(?=\S)")
_BOLD = re.compile(r"bold|black|heavy|demi", re.IGNORECASE)
_AT_THE_EDGE = 0.07
_ADDRESS = re.compile(r"https?://[^\s\u2026]{4,500}(?![^\s]*\u2026)")
_PRINTED_ON = re.compile(
    r"^\d{1,4}[./-]\d{1,2}[./-]\d{2,4},?\s+(?:klo\s+)?\d{1,2}[.:]\d\d(?:\s*[AP]M)?", re.IGNORECASE
)


@dataclass
class _Line:
    text: str
    left: float
    right: float
    # How high it stands on the page.
    base: float
    # Of its letters, in points.
    size: float
    bold: bool
    # How wide its first word is.
    word: float
    # It ends in the middle of a word.
    broken: bool = False


@dataclass
class _Block:
    """Lines that belong together."""

    lines: list[_Line]
    kind: Kind = "text"

    @property
    def text(self) -> str:
        said = ""
        for line in self.lines:
            said += line.text + (_BROKEN[0] if line.broken else " ")
        return said.rstrip()

    @property
    def left(self) -> float:
        return min(line.left for line in self.lines)


@dataclass
class _Letters:
    """The line that's being read."""

    text: str = ""
    boxes: list[tuple[float, float]] = field(default_factory=list)
    base: float = 0
    word: float | None = None
    sizes: list[float] = field(default_factory=list)
    bold: list[bool] = field(default_factory=list)


def parts_of_pdf(data: bytes) -> Parts:
    pages: list[tuple[float, list[_Line]]] = []
    with opened_pdf(data) as document:
        with_tex = made_with_tex(document)
        left = _MOST_LETTERS
        for index in range(min(len(document), MAX_PAGES)):
            page = document[index]
            text_page = page.get_textpage()
            count = min(pdfium_c.FPDFText_CountChars(text_page.raw), left)
            left -= count
            pages.append((page.get_height(), list(_lines(text_page.raw, count))[:_MOST_LINES]))
            text_page.close()
            page.close()
    url = _take_out_the_edges(pages)
    blocks = [block for _, lines in pages for block in _blocks(lines)]
    _join_across_pages(blocks)
    _name_kinds(blocks)
    if not blocks:
        return Parts([], url)
    said = whole_words("\n".join(block.text for block in blocks), with_tex=with_tex).split("\n")
    parts = [
        Part(block.kind, _without_bullet(tidy_line(text)))
        for block, text in zip(blocks, said, strict=True)
    ]
    return Parts([part for part in parts if part.text], url)


def _lines(page: Any, count: int) -> Iterator[_Line]:
    now = _Letters()
    for index in range(count):
        letter = chr(pdfium_c.FPDFText_GetUnicode(page, index))
        if letter in "\r\n" or letter in _BROKEN:
            if line := _as_line(now, broken=letter in _BROKEN):
                yield line
            now = _Letters()
            continue
        if letter.isspace():
            if now.boxes and now.word is None:
                now.word = now.boxes[-1][1] - now.boxes[0][0]
            now.text += " "
            continue
        if now.text[-1:] in ("", " "):
            size, bold = _font(page, index)
            now.sizes.append(size)
            now.bold.append(bold)
        now.text += letter
        if box := _box(page, index):
            now.boxes.append(box)
            now.base = now.base or _height(page, index)
    if line := _as_line(now):
        yield line


def _as_line(read: _Letters, *, broken: bool = False) -> _Line | None:
    if not read.text.strip() or not read.boxes:
        return None
    left = min(start for start, _ in read.boxes)
    right = max(end for _, end in read.boxes)
    # An emoji comes in two halves.
    text = read.text.encode("utf-16", "surrogatepass").decode("utf-16", "replace")
    return _Line(
        " ".join(text.split()), left, right, read.base, statistics.median(read.sizes),
        all(read.bold), right - left if read.word is None else read.word, broken,
    )  # fmt: skip


def _box(page: Any, index: int) -> tuple[float, float] | None:
    left, right, bottom, top = (ctypes.c_double() for _ in range(4))
    found = pdfium_c.FPDFText_GetCharBox(page, index, left, right, bottom, top)
    return (left.value, right.value) if found else None


def _height(page: Any, index: int) -> float:
    x, y = ctypes.c_double(), ctypes.c_double()
    pdfium_c.FPDFText_GetCharOrigin(page, index, x, y)
    return y.value


def _font(page: Any, index: int) -> tuple[float, bool]:
    """How large the letters are on the page, and whether they're bold."""
    matrix = pdfium_c.FS_MATRIX()
    scale = 1.0
    if pdfium_c.FPDFText_GetMatrix(page, index, matrix):
        scale = (matrix.c**2 + matrix.d**2) ** 0.5
    name = ctypes.create_string_buffer(120)
    pdfium_c.FPDFText_GetFontInfo(page, index, name, len(name), ctypes.c_int())
    bold = _BOLD.search(name.value.decode("utf-8", "replace")) is not None
    bold = bold or pdfium_c.FPDFText_GetFontWeight(page, index) >= 600
    return pdfium_c.FPDFText_GetFontSize(page, index) * scale, bold


def _take_out_the_edges(pages: Sequence[tuple[float, list[_Line]]]) -> str | None:
    """Page numbers, and what a browser or a letterhead prints on every page. Returns the address
    of the page if it's there."""

    def at_the_edge(line: _Line, height: float) -> bool:
        return not height * _AT_THE_EDGE < line.base < height * (1 - _AT_THE_EDGE)

    def shape(line: _Line) -> str:
        return re.sub(r"\d+", "0", line.text)

    seen = Counter(
        said
        for height, lines in pages
        for said in {shape(line) for line in lines if at_the_edge(line, height)}
    )
    url: str | None = None
    for height, lines in pages:
        kept: list[_Line] = []
        for line in lines:
            if not at_the_edge(line, height):
                kept.append(line)
            elif address := _ADDRESS.search(line.text):
                url = url or address[0]
            elif not (
                seen[shape(line)] > 1
                or PAGE_NUMBER.fullmatch(line.text)
                or _PRINTED_ON.match(line.text)
            ):
                kept.append(line)
        lines[:] = kept
    return url


# Which lines belong together


def _blocks(lines: Sequence[_Line]) -> Iterator[_Block]:
    usual = _usual_distance(lines)
    edges = _edges(lines)
    block: list[_Line] = []
    for index, line in enumerate(lines):
        if block and not _goes_on(block, line, usual, edges[index - 1]):
            yield _Block(block)
            block = []
        block.append(line)
    if block:
        yield _Block(block)


def _goes_on(block: Sequence[_Line], line: _Line, usual: float, edge: float) -> bool:
    before = block[-1]
    if before.broken:
        return True
    if _starts_an_item(line.text):
        return False
    if abs(line.size - before.size) > 0.08 * before.size or line.bold != before.bold:
        return False
    if not 0 < before.base - line.base <= max(usual * 1.15, before.size * 1.05):
        return False
    # The next word would have fitted, so somebody ended the line on purpose.
    if before.right + 0.25 * line.size + line.word < edge - 0.5 * line.size:
        return False
    if len(block) > 1:
        return abs(line.left - before.left) < 0.3 * line.size
    # The first line of a paragraph can stand further in, and a bullet further out.
    return abs(line.left - before.left) < 4 * line.size


def _starts_an_item(text: str) -> bool:
    return (BULLET_AT_START.match(text) or _TYPED_BULLET.match(text)) is not None


def _without_bullet(text: str) -> str:
    return _TYPED_BULLET.sub("", BULLET_AT_START.sub("", text))


def _usual_distance(lines: Sequence[_Line]) -> float:
    """From one line to the next within a paragraph: the smallest one that isn't rare."""
    found = Counter(
        round(one.base - next_.base)
        for one, next_ in pairwise(lines)
        if abs(one.size - next_.size) < 0.5
        and 0.8 * one.size < one.base - next_.base < 2.2 * one.size
    )
    if not found:
        return 0
    often = max(found.values()) * 0.25
    return min(distance for distance, times in found.items() if times >= often) + 1


def _edges(lines: Sequence[_Line]) -> list[float]:
    """How far each line could go. In a page with columns, that's up to the next column."""
    # What stands to the right of each line, at the same height.
    beside = [
        min(
            (
                other.left
                for other in lines
                if other.left > line.right and abs(other.base - line.base) < 0.6 * line.size
            ),
            default=float("inf"),
        )
        for line in lines
    ]
    edges: list[float] = []
    for line in lines:
        column = [
            next_
            for next_, other in zip(beside, lines, strict=True)
            if abs(other.left - line.left) < 4 * line.size and other.right < next_
        ]
        limit = min(column, default=float("inf"))
        if line.right > limit:
            limit = float("inf")
        edges.append(
            max(
                other.right
                for other in lines
                if other.right <= max(limit, line.right) and other.left < line.right
            )
        )
    return edges


def _join_across_pages(blocks: list[_Block]) -> None:
    """A sentence can go on at the top of the next page or column."""
    index = 1
    while index < len(blocks):
        before, after = blocks[index - 1], blocks[index]
        last, first = before.lines[-1], after.lines[0]
        goes_on = last.broken or (
            first.base > last.base
            and abs(first.size - last.size) < 0.08 * last.size
            and first.text[:1].islower()
            and not re.search(r"[.!?:;]$", last.text)
            and len(last.text) > 25
        )
        if goes_on:
            before.lines += after.lines
            del blocks[index]
        else:
            index += 1


# What they are


def _name_kinds(blocks: Sequence[_Block]) -> None:
    weights: Counter[tuple[float, bool]] = Counter()
    for block in blocks:
        for line in block.lines:
            weights[round(line.size, 1), line.bold] += len(line.text)
    if not weights:
        return
    size, bold = weights.most_common(1)[0][0]
    for block in blocks:
        first, said = block.lines[0], block.text
        if _starts_an_item(said):
            block.kind = "item"
        elif len(said) <= LONGEST_HEADING and (
            first.size > 1.09 * size
            or (first.bold and not bold and first.size > 0.95 * size and said[-1] not in ".,")
        ):
            block.kind = "heading"
    index = 1
    while index < len(blocks):
        run = _further_in(blocks, index)
        before = blocks[index - 1]
        if run and (len(run) > 1 or before.kind == "heading" or before.text.endswith(":")):
            for block in run:
                block.kind = "item"
        index += max(1, len(run))


def _further_in(blocks: Sequence[_Block], start: int) -> list[_Block]:
    """The blocks from there on that stand further in than the one before them, or after them when
    a new column begins there. Browsers draw the bullets of a list, so there's no letter for
    them."""
    first = blocks[start]
    size = first.lines[0].size
    run: list[_Block] = []
    for block in blocks[start:]:
        if block.kind != "text" or abs(block.left - first.left) > 1.5:
            break
        run.append(block)
    around = [blocks[start - 1], *blocks[start + len(run) : start + len(run) + 1]]
    steps = (first.left - each.left for each in around)
    return run if any(0.8 * size < step < 6 * size for step in steps) else []


# For whoever reads them


def as_html(parts: Sequence[Part]) -> str:
    out: list[str] = []
    for kind, group in groupby(parts, key=lambda part: part.kind):
        tag = {"heading": "h3", "text": "p", "item": "li"}[kind]
        said = "".join(f"<{tag}>{escape(part.text)}</{tag}>" for part in group)
        out.append(f"<ul>{said}</ul>" if kind == "item" else said)
    return "".join(out)
