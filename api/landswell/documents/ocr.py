"""The words on a scan or a photo, read by Tesseract on our own server.

Most work certificates and diplomas are on paper, and many carry a personal identity code. Read
here, they can be sorted and covered without any model provider seeing them.
"""

import os
import re
import time
from collections import defaultdict
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, replace
from itertools import pairwise
from pathlib import Path
from typing import TYPE_CHECKING

from PIL import Image

if TYPE_CHECKING:
    from tesserocr import PyTessBaseAPI

# How long a page should be, in dots, which is what an office scanner makes of a sheet of paper.
DOTS = 2_480
_TO_AN_INCH = 212
_DATA = Path(__file__).with_name("tessdata")
# It goes by all four at once. The first one counts a little more, and Finnish has the most letters.
_LANGUAGES = "fin+eng+swe+deu"
# How sure it has to be, out of a hundred: of a page, and of one word. Out of a page that stands on
# its head it makes words at 60.
_CLEAR, _A_WORD = 80, 30
# With fewer, there's nothing to find out by turning the page.
_FEW_WORDS = 5
# For one page, and for all of them. A clear one takes half a second.
_MILLISECONDS, _SECONDS = 6_000, 20.0
# After so long without a word it's full of grain, and so are the others, which came from the same
# phone or scanner.
_IN_VAIN = 2.0

# Parts of the page's width and height, from its top left corner: left, top, right, bottom
Box = tuple[float, float, float, float]


@dataclass(frozen=True)
class _Word:
    start: int
    end: int
    line: int
    box: Box


@dataclass(frozen=True)
class Read:
    """The words of one page. Without any, there are none, or it couldn't make them out."""

    text: str = ""
    # How far the page has to be turned to stand upright, in degrees and clockwise
    turn: int = 0
    words: tuple[_Word, ...] = ()
    confidence: float = 0

    @property
    def is_clear(self) -> bool:
        return self.confidence >= _CLEAR

    def places(self, start: int, end: int) -> Iterator[Box]:
        """Where these characters stand on the upright page, line by line."""
        lines: dict[int, list[Box]] = defaultdict(list)
        for word in self.words:
            if word.start < end and word.end > start:
                lines[word.line].append(word.box)
        for boxes in lines.values():
            lefts, tops, rights, bottoms = zip(*boxes, strict=True)
            yield min(lefts), min(tops), max(rights), max(bottoms)


def read_pictures(pictures: Sequence[Image.Image], *, may_turn: bool = True) -> list[Read]:
    """The words on each page. It takes about half a second for each, and `may_turn` says whether to
    try again with one that lies on its side."""
    # One page after the other is quick enough, and there's one processor.
    os.environ.setdefault("OMP_THREAD_LIMIT", "1")
    # It takes a moment to load, and few requests need it.
    from tesserocr import OEM, PSM, PyTessBaseAPI

    until = time.monotonic() + _SECONDS
    result: list[Read] = []
    turn = 0
    with PyTessBaseAPI(path=str(_DATA), lang=_LANGUAGES, oem=OEM.LSTM_ONLY, psm=PSM.AUTO) as reader:
        for picture in pictures:
            if time.monotonic() > until:
                result.append(Read())
                continue
            # They mostly all lie the same way.
            began = time.monotonic()
            found = _read(reader, picture, turn)
            if not found.words and time.monotonic() - began > _IN_VAIN:
                until = began
            if may_turn and not found.is_clear and len(found.words) >= _FEW_WORDS:
                found = max(
                    (found, *_turned(reader, picture, turn)), key=lambda read: read.confidence
                )
                # When it isn't that, it won't be that with the next one either.
                may_turn = found.is_clear
            turn = found.turn
            result.append(found if found.is_clear else Read())
    return result


def _turned(reader: "PyTessBaseAPI", picture: Image.Image, before: int) -> Iterator[Read]:
    for more in (180, 90, 270):
        found = _read(reader, picture, (before + more) % 360)
        yield found
        if found.is_clear:
            return


def _read(reader: "PyTessBaseAPI", picture: Image.Image, turn: int) -> Read:
    # Pillow turns the other way round.
    shown = picture.rotate(-turn, expand=True) if turn else picture
    grey = shown.convert("L")
    wide, high = grey.size
    reader.SetImageBytes(grey.tobytes(), wide, high, 1, wide)  # type: ignore[arg-type]
    reader.SetSourceResolution(_TO_AN_INCH)
    if not reader.Recognize(_MILLISECONDS):
        return Read(turn=turn)
    found = _words_of(reader, wide, high)
    # It can also read lines that run up or down the page, but nobody else likes to.
    if found.is_clear and (more := _to_stand(found.words)):
        return _read(reader, picture, (turn + more) % 360)
    return replace(found, turn=turn)


def _words_of(reader: "PyTessBaseAPI", wide: int, high: int) -> Read:
    from tesserocr import RIL, iterate_level

    text = ""
    line = 0
    words: list[_Word] = []
    sure = letters = 0.0
    places = reader.GetIterator()
    if places is None:
        return Read()
    for place in iterate_level(places, RIL.WORD):
        if place.Empty(RIL.WORD):
            continue
        word = as_code(place.GetUTF8Text(RIL.WORD).strip())
        if place.IsAtBeginningOf(RIL.TEXTLINE):
            line += 1
        confidence = place.Confidence(RIL.WORD)
        size = sum(map(str.isalnum, word))
        if not size or (confidence < _A_WORD and sum(map(str.isdigit, word)) < 5):
            continue
        sure, letters = sure + confidence * size, letters + size
        new = not words or words[-1].line != line
        text += ("\n" if new else " ") if text else ""
        left, top, right, bottom = place.BoundingBox(RIL.WORD)
        box = (left / wide, top / high, right / wide, bottom / high)
        words.append(_Word(len(text), len(text) + len(word), line, box))
        text += word
    return Read(text, words=tuple(words), confidence=sure / letters) if words else Read()


def _to_stand(words: Sequence[_Word]) -> int:
    """How far a page has to be turned whose lines don't run from left to right."""
    across = down = 0.0
    for one, other in pairwise(words):
        if one.line == other.line:
            across += other.box[0] - one.box[0]
            down += other.box[1] - one.box[1]
    if abs(across) >= abs(down):
        return 0
    return 270 if down > 0 else 90


# Digits that were taken for letters, in what has the shape of a personal identity code. The last
# character of one can be a letter.
_CODE = re.compile(
    r"(\W?)([\dOoQDIl|SsZBg]{6}(?:[\dOoQDIl|SsZBg]{2})?)([-+\u2013\u2014A-F]?)"
    r"([\dOoQDIl|SsZBg]{3,4})([\dA-Z]?\W?)"
)
_DIGITS = str.maketrans("OoQDIl|SsZBg", "000011155289")


def as_code(word: str) -> str:
    """Each character stays where it is, so that places on the page still fit."""
    found = _CODE.fullmatch(word)
    if found is None or sum(map(str.isdigit, word)) < 6:
        return word
    before, day, sign, number, rest = found.groups()
    sign = "-" if sign in "\u2013\u2014" and sign else sign
    return f"{before}{day.translate(_DIGITS)}{sign}{number.translate(_DIGITS)}{rest}"
