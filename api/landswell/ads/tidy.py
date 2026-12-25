"""The headings, paragraphs and lists of an ad, out of the HTML that a site made for it.

Pages are built from boxes that don't say what's in them. Without the boxes, "Location" and
"Helsinki" would run together, so each one with words of its own becomes a paragraph. Rows of a
small table become "Location: Helsinki", typed bullets become a list, and a short line that
introduces something becomes a heading.
"""

import html
import re
from collections.abc import Iterator
from dataclasses import dataclass, replace
from itertools import groupby, islice, pairwise

from lxml.etree import LxmlError, _Element
from lxml.html import HTMLParser, document_fromstring

from landswell.ads.labels import label_kind
from landswell.ads.plain import BULLET, is_heading, text_to_html
from landswell.sources.text import sanitize_html

# Things on a page that nobody reads as a part of the text.
SKIPPED = {
    *("script", "style", "noscript", "template", "head", "title", "meta", "link", "base"),
    *("svg", "math", "img", "picture", "video", "audio", "canvas", "map", "iframe", "object"),
    *("embed", "button", "input", "select", "textarea", "option", "datalist", "progress"),
}
_INLINE = {
    *("a", "abbr", "b", "bdi", "button", "cite", "code", "data", "del", "em", "font", "i"),
    *("ins", "kbd", "label", "mark", "q", "s", "samp", "small", "span", "strong", "sub", "sup"),
    *("time", "u", "var", "wbr"),
}
_HEADINGS = {"h1", "h2", "h3", "h4", "h5", "h6"}
# A cell or a row with more in it than this holds a part of the page, not a fact.
_LONGEST_CELL = 120
_LONGEST_ROW = 160
# What's hidden and longer than this is a part of the ad that opens with a click.
_LONGEST_HIDDEN = 600
# More than any page with one job on it. A page that someone made to keep us busy is longer.
MOST_ELEMENTS = 50_000
_MOST_TO_READ = 80_000
_LONGEST_WORD = 300
_NAMED_A_HEADING = re.compile(
    r"(?:^|[-_ ])(?:heading|headline|subtitle|title|header)(?:$|[-_ ])", re.IGNORECASE
)


@dataclass
class Piece:
    """A heading, a paragraph or one line of a list."""

    # "p", "li", or "h2" to "h6"
    tag: str
    html: str
    text: str
    # The element that its last words stand in.
    source: _Element
    # How deep in lists within lists.
    depth: int = 1
    # In a box, so the page doesn't say that it's a paragraph.
    boxed: bool = False


@dataclass(frozen=True)
class _Style:
    bold: bool = False
    italic: bool = False
    link: str = ""

    def around(self, words: str) -> str:
        if self.italic:
            words = f"<em>{words}</em>"
        if self.bold:
            words = f"<strong>{words}</strong>"
        if self.link:
            words = f'<a href="{html.escape(self.link)}">{words}</a>'
        return words


# A few words in one style. A line break is a run of its own.
type _Run = tuple[_Style, str]
_BREAK = "\n"


def parse_html(source: str | bytes) -> _Element | None:
    """The page as a tree. Bytes have to be UTF-8."""
    content = source.encode() if isinstance(source, str) else source
    if not content.strip():
        return None
    parser = HTMLParser(encoding="utf-8", remove_comments=True, remove_pis=True)
    try:
        return document_fromstring(content, parser=parser)
    except (LxmlError, ValueError):  # There's no HTML in it.
        return None


def is_endless(page: _Element) -> bool:
    return next(islice(page.iter(), MOST_ELEMENTS, None), None) is not None


def tidy_html(source: str) -> str:
    """The same ad with nothing but its structure."""
    page = parse_html(source)
    return "" if page is None or is_endless(page) else pieces_to_html(pieces_of(page))


def pieces_of(element: _Element) -> list[Piece]:
    reader = _Reader()
    reader.read(element, _Style())
    reader.end_line()
    return _with_headings(_with_lists(reader.pieces))


def pieces_to_html(pieces: list[Piece]) -> str:
    out: list[str] = []
    depth = 0
    for piece in pieces:
        wanted = min(piece.depth, depth + 1) if piece.tag == "li" else 0
        out.append("</li></ul>" * (depth - wanted))
        if piece.tag != "li":
            out.append(f"<{piece.tag}>{piece.html}</{piece.tag}>")
        else:
            out.append(f"{'<ul>' if wanted > depth else '</li>'}<li>{piece.html}")
        depth = wanted
    out.append("</li></ul>" * depth)
    return sanitize_html("".join(out))


def text_of(element: _Element) -> str:
    return " ".join("".join(str(text) for text in element.itertext()).split())


def says_more_than(element: _Element, length: int) -> bool:
    """Without reading all of it."""
    for text in element.itertext():
        length -= len(str(text).strip())
        if length < 0:
            return True
    return False


class _Reader:
    """Goes through a page from top to bottom and writes down its lines."""

    def __init__(self) -> None:
        self.pieces: list[Piece] = []
        self._left = _MOST_TO_READ
        self._line: list[_Run] = []
        self._source: _Element | None = None
        # What the next line will be.
        self._tag = "p"
        self._boxed = True
        self._depth = 0
        # The line of a list that we're in, when it has begun.
        self._item: Piece | None = None

    def read(self, element: _Element, style: _Style) -> None:
        self._say(element.text, style, element)
        before: _Element | None = None
        # Whether it's one short line of facts. We look once, and only when it matters.
        is_a_row: bool | None = None
        for child in element:
            if isinstance(child.tag, str):
                if before is not None and not before.tail and self._line:
                    if is_a_row is None:
                        is_a_row = element.tag != "p" and not says_more_than(element, _LONGEST_ROW)
                    if is_a_row:
                        self._line.append((style, _between(before, child)))
                self._read_child(child, style)
            self._say(child.tail, style, element)
            before = child

    def _read_child(self, child: _Element, style: _Style) -> None:
        tag = child.tag
        # Parts of a page that open with a click have a button for a heading.
        in_heading = tag == "button" and self._tag in _HEADINGS
        if (tag in SKIPPED and not in_heading) or _is_hidden(child):
            return
        if tag == "br":
            self._line.append((style, _BREAK))
        elif tag in _INLINE:
            self.read(child, _styled(child, style))
        elif tag in _HEADINGS:
            self._read_box(child, style, "h2" if tag == "h1" else tag)
        elif tag == "li":
            self._read_item(child, style)
        elif tag in ("ul", "ol"):
            self._depth += 1
            self._read_box(child, style, self._tag)
            self._depth -= 1
        elif tag == "tr" and (facts := _facts_in_row(child)):
            self.end_line()
            self._say(facts, style, child)
            self.end_line()
        elif tag == "dt" and (value := _value_of(child)) is not None:
            self.end_line()
            self._say(f"{text_of(child).rstrip(' :')}: {text_of(value)}", style, child)
            self.end_line()
        elif (
            tag == "dd"
            and (label := child.getprevious()) is not None
            and (label.tag == "dt" and _value_of(label) is child)
        ):
            return  # It's on the line of its label.
        else:
            self._read_box(child, style, self._tag)

    def _read_box(self, box: _Element, style: _Style, tag: str) -> None:
        self.end_line()
        before = (self._tag, self._boxed)
        self._tag, self._boxed = tag, box.tag != "p"
        self.read(box, style)
        self.end_line()
        self._tag, self._boxed = before

    def _read_item(self, item: _Element, style: _Style) -> None:
        self.end_line()
        before, self._item = self._item, None
        self._read_box(item, style, "li")
        self._item = before

    def _say(self, words: str | None, style: _Style, source: _Element) -> None:
        if not words or self._left <= 0:
            return
        self._left -= len(words.strip())
        if words.count("\n\n") >= 2 and len(words) > 400:
            # Typed line by line, for a page that shows line breaks as they are.
            self.end_line()
            if (typed := parse_html(text_to_html(words))) is not None:
                self.pieces += [replace(piece, source=source) for piece in pieces_of(typed)]
            return
        self._line.append((style, _one_line(words)))
        if words.strip():
            self._source = source

    def end_line(self) -> None:
        line, self._line = self._line, []
        for run in _paragraphs(line):
            text = _text(run)
            if self._source is None or not re.search(r"\w", text):
                continue
            piece = Piece(
                self._tag, _markup(run), text, self._source, max(self._depth, 1), self._boxed
            )
            if self._tag == "li" and self._item is not None:
                self._item.html += f"<br>{piece.html}"
                self._item.text += f"\n{piece.text}"
                continue
            if self._tag == "li":
                self._item = piece
            self.pieces.append(piece)


def _one_line(words: str) -> str:
    """With one space where there was any, and without words that go on for ever."""
    said = re.sub(r"[ \t\r\n\f\u00a0]+", " ", words)
    if len(said) <= _LONGEST_WORD:
        return said
    return " ".join(word[:_LONGEST_WORD] for word in said.split(" "))


def _between(one: _Element, other: _Element) -> str:
    """What goes between boxes in a row that only look apart on the screen. Word and Google Docs
    cut words in two like that as well, so both have to look like something of their own."""
    if one.tag not in _INLINE or other.tag not in _INLINE:
        return ""
    before, after = text_of(one), text_of(other)
    if not (before and after and (before[-1].isalnum() or before[-1] in ".,)")):
        return ""
    if after[0].islower() or not after[0].isalnum():
        return ""
    if label_kind(before):
        return ": "
    return " \u00b7 " if one.tag == other.tag == "span" else " "


# Lines


def _paragraphs(line: list[_Run]) -> Iterator[list[_Run]]:
    """Two breaks in a row begin a new paragraph, and so does a typed bullet."""
    paragraph: list[_Run] = []
    breaks = 0
    for style, words in line:
        if words == _BREAK:
            breaks += 1
            continue
        if not words.strip() and (breaks or not paragraph):
            continue
        if breaks and paragraph:
            if breaks > 1 or BULLET.match(words) or BULLET.match(_text(paragraph)):
                yield paragraph
                paragraph = []
            else:
                paragraph.append((style, _BREAK))
        breaks = 0
        paragraph.append((style, words))
    if paragraph:
        yield paragraph


def _text(line: list[_Run]) -> str:
    said = "".join(words for _, words in line)
    return "\n".join(" ".join(part.split()) for part in said.split(_BREAK))


def _markup(line: list[_Run]) -> str:
    out: list[str] = []
    for style, runs in groupby(line, key=lambda run: run[0]):
        words = "".join(words for _, words in runs)
        core = words.strip()
        if not core:
            out.append(words)
            continue
        # The spaces around bold words aren't bold.
        start = words.index(core)
        styled = style.around(html.escape(core, quote=False))
        out.append(f"{words[:start]}{styled}{words[start + len(core) :]}")
    return re.sub(r" *\n *", "<br>", re.sub(r" {2,}", " ", "".join(out)).strip())


def _styled(element: _Element, style: _Style) -> _Style:
    match element.tag:
        case "strong" | "b":
            return replace(style, bold=True)
        case "em" | "i":
            return replace(style, italic=True)
        case "a":
            address = (element.get("href") or "").strip()
            keep = address.startswith(("http://", "https://", "mailto:"))
            return replace(style, link=address) if keep else style
        case _:
            return style


def _is_hidden(element: _Element) -> bool:
    look = (element.get("style") or "").replace(" ", "").lower()
    hidden = element.get("hidden") is not None or "display:none" in look
    return hidden and not says_more_than(element, _LONGEST_HIDDEN)


# Facts in tables


def _facts_in_row(row: _Element) -> str | None:
    """ "Location: Helsinki" from a row with two cells. A table that's there for the layout has
    longer ones."""
    cells = [cell for cell in row if cell.tag in ("td", "th")]
    if len(cells) < 2 or not all(_is_short(cell) for cell in cells):
        return None
    said = [words for cell in cells if (words := text_of(cell))]
    return f"{said[0].rstrip(' :')}: {said[1]}" if len(said) == 2 else ", ".join(said) or None


def _value_of(term: _Element) -> _Element | None:
    """The one short value that a term in a list of terms has."""
    value = term.getnext()
    if value is None or value.tag != "dd" or not (_is_short(value) and _is_short(term)):
        return None
    after = value.getnext()
    return value if after is None or after.tag != "dd" else None


def _is_short(element: _Element) -> bool:
    return element.find(".//li") is None and len(text_of(element)) <= _LONGEST_CELL


# What the tags don't say


def _with_lists(pieces: list[Piece]) -> list[Piece]:
    for piece in pieces:
        if piece.tag == "p" and (bullet := BULLET.match(piece.text)):
            piece.tag = "li"
            piece.text = piece.text[bullet.end() :]
            piece.html = piece.html.replace(html.escape(bullet[0].strip()), "", 1).strip()
    return pieces


def _with_headings(pieces: list[Piece]) -> list[Piece]:
    for piece, following in pairwise(pieces):
        if piece.tag != "p" or following.tag in _HEADINGS or "\n" in piece.text:
            continue
        named = _NAMED_A_HEADING.search(piece.source.get("class") or "")
        looks_like_one = piece.boxed and is_heading(piece.text)
        if (named and len(piece.text) <= 80) or looks_like_one:
            piece.tag = "h3"
            piece.html = html.escape(piece.text, quote=False)
    return pieces
