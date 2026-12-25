"""The pages of a PDF that's nothing but pictures, for a model that can see.

A model looks at every picture with about the same number of dots, however large it is. So a page
goes there in pieces, each small enough to stay as sharp as it is. They overlap a little, so that
every line is whole in one of them.
"""

import math
from collections.abc import Iterator

from landswell.documents.extract import opened_pdf
from landswell.llm.providers import Picture
from landswell.typeset.pages import GREY, png

# Gemma 4 sees 280 squares of 48 by 48 dots in a picture, unless it's told to look closer.
MOST_DOTS = 280 * 48 * 48
# 150 dots to an inch of an A4 page. The small print has letters 20 dots high then.
_WIDTH = 1240
_OVERLAP = 60
# A page that's as long as a web site would fill our memory.
_MOST_ON_A_PAGE = 6_000_000
# Paper has specks in every shade. Sixteen shades are enough to read by and take a third of the
# room.
_FEWER_SHADES = bytes(shade // 16 * 17 for shade in range(256))
# With less ink than this, there are no words on it.
_LEAST_INK = 0.002


def scanned(pdf: bytes, pages: int = 3) -> list[Picture]:
    """The first pages from top to bottom, without what's empty."""
    drawn: list[tuple[int, int, bytes]] = []
    with opened_pdf(pdf) as document:
        for index in range(min(len(document), pages)):
            page = document[index]
            width, height = page.get_size()
            scale = min(_WIDTH / width, math.sqrt(_MOST_ON_A_PAGE / (width * height)))
            dots = page.render(scale=scale, grayscale=True)
            rows = memoryview(dots.buffer).cast("B")
            wide, stride = dots.width, dots.stride
            shades = b"".join(
                bytes(rows[row * stride : row * stride + wide]) for row in range(dots.height)
            )
            drawn.append((wide, dots.height, shades.translate(_FEWER_SHADES)))
            page.close()
    return [
        Picture("image/png", png(wide, len(piece) // wide, GREY, _rows(piece, wide)))
        for wide, high, shades in drawn
        for piece in _pieces(shades, wide, high)
        if len(piece) - piece.count(255) > _LEAST_INK * len(piece)
    ]


def _pieces(shades: bytes, wide: int, high: int) -> Iterator[bytes]:
    tall = max(MOST_DOTS // wide, 2 * _OVERLAP)
    # All of the same height, so that the last one isn't a sliver.
    count = max(1, math.ceil((high - _OVERLAP) / (tall - _OVERLAP)))
    step = (high - _OVERLAP) / count
    for number in range(count):
        top, end = round(number * step), round((number + 1) * step) + _OVERLAP
        yield shades[top * wide : min(end, high) * wide]


def _rows(shades: bytes, wide: int) -> Iterator[bytes]:
    for start in range(0, len(shades), wide):
        yield shades[start : start + wide]
