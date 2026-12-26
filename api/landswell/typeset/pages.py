"""The pages of a PDF as pictures, so that people see their choices without downloading it, the
pages of two PDFs in one, and a signature as a picture for Word."""

import asyncio
import io
import struct
import zlib
from collections.abc import Iterable
from typing import Any

import pypdfium2 as pdfium
import pypdfium2.raw as pdfium_c

from landswell.documents.extract import pdfium_lock
from landswell.typeset.ink import Ink

# Enough for a sharp page at half the width of a large screen.
WIDTH = 1240
# Dots in a centimetre of a signature, which is as fine as a good printer.
_DOTS = 236
# One shade for every dot of a PNG, or red, green and blue, or a shade and how much of it there is.
GREY, _COLOURED, _GREY_AND_CLEAR = 0, 2, 4


async def pictures(pdf: bytes, width: int = WIDTH) -> list[bytes]:
    return await asyncio.to_thread(_pictures, pdf, width)


async def in_one(first: bytes, *others: bytes) -> bytes:
    """The others behind the first, whose name it keeps. The links still work."""
    return await asyncio.to_thread(_in_one, first, *others)


def _in_one(first: bytes, *others: bytes) -> bytes:
    file = io.BytesIO()
    with pdfium_lock, pdfium.PdfDocument(first) as together:
        for other in others:
            with pdfium.PdfDocument(other) as more:
                together.import_pages(more)
        together.save(file)
    return file.getvalue()


def signature(ink: Ink) -> bytes:
    """Black, and nothing around it, so that it goes with any paper."""
    with pdfium_lock, pdfium.PdfDocument.new() as document:
        page = document.new_page(ink.width, ink.height)
        # All of it is one drawing. The inside of an "o" stays empty, because there its shape goes
        # round the other way.
        drawing = pdfium_c.FPDFPageObj_CreateNewPath(0, 0)
        for (x, y), *others in ink.corners():
            pdfium_c.FPDFPath_MoveTo(drawing, x, ink.height - y)
            for x, y in others:
                pdfium_c.FPDFPath_LineTo(drawing, x, ink.height - y)
            pdfium_c.FPDFPath_Close(drawing)
        pdfium_c.FPDFPath_SetDrawMode(drawing, pdfium_c.FPDF_FILLMODE_WINDING, False)
        pdfium_c.FPDFPage_InsertObject(page.raw, drawing)
        page.gen_content()
        scale: Any = ink.step * _DOTS
        drawn = page.render(scale=scale, grayscale=True)
        width, height, stride = drawn.width, drawn.height, drawn.stride
        shades = bytes(drawn.buffer)
    # Where it's white, the paper shines through.
    ink_there = shades.translate(bytes(range(255, -1, -1)))
    rows = [bytearray(2 * width) for _ in range(height)]
    for number, row in enumerate(rows):
        row[1::2] = ink_there[number * stride : number * stride + width]
    return png(width, height, _GREY_AND_CLEAR, rows)


def _pictures(pdf: bytes, width: int) -> list[bytes]:
    pages: list[tuple[int, int, int, bytes]] = []
    with pdfium_lock, pdfium.PdfDocument(pdf) as document:
        for page in document:
            drawn = page.render(scale=width / page.get_width(), rev_byteorder=True)
            pages.append((drawn.width, drawn.height, drawn.stride, bytes(drawn.buffer)))
    return [
        png(
            wide,
            high,
            _COLOURED,
            (dots[row * stride : row * stride + wide * 3] for row in range(high)),
        )
        for wide, high, stride, dots in pages
    ]


def png(width: int, height: int, kind: int, rows: Iterable[bytes | bytearray]) -> bytes:
    """Each row begins with a zero, for "as it is"."""
    dots = zlib.compress(b"".join(b"\0" + row for row in rows), 6)
    size = struct.pack(">IIBBBBB", width, height, 8, kind, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + b"".join(
        struct.pack(">I", len(data)) + name + data + struct.pack(">I", zlib.crc32(name + data))
        for name, data in ((b"IHDR", size), (b"IDAT", dots), (b"IEND", b""))
    )
