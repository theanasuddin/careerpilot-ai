"""The pages of a PDF as pictures, so that people see their choices without downloading it. And
the pages of two PDFs in one."""

import asyncio
import io
import struct
import zlib

import pypdfium2 as pdfium

from careerpilot.documents.extract import pdfium_lock

# Enough for a sharp page at half the width of a large screen.
WIDTH = 1240


async def pictures(pdf: bytes, width: int = WIDTH) -> list[bytes]:
    return await asyncio.to_thread(_pictures, pdf, width)


async def in_one(first: bytes, second: bytes) -> bytes:
    """The second one behind the first, whose name it keeps. The links still work."""
    return await asyncio.to_thread(_in_one, first, second)


def _in_one(first: bytes, second: bytes) -> bytes:
    file = io.BytesIO()
    with pdfium_lock, pdfium.PdfDocument(first) as both, pdfium.PdfDocument(second) as more:
        both.import_pages(more)
        both.save(file)
    return file.getvalue()


def _pictures(pdf: bytes, width: int) -> list[bytes]:
    pages: list[tuple[int, int, int, bytes]] = []
    with pdfium_lock, pdfium.PdfDocument(pdf) as document:
        for page in document:
            drawn = page.render(scale=width / page.get_width(), rev_byteorder=True)
            pages.append((drawn.width, drawn.height, drawn.stride, bytes(drawn.buffer)))
    return [_png(*page) for page in pages]


def _png(width: int, height: int, stride: int, pixels: bytes) -> bytes:
    """Red, green and blue for every dot, row by row. Each row begins with a zero, for "as it
    is"."""
    rows = b"".join(
        b"\0" + pixels[row * stride : row * stride + width * 3] for row in range(height)
    )
    size = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    parts = [(b"IHDR", size), (b"IDAT", zlib.compress(rows, 6)), (b"IEND", b"")]
    return b"\x89PNG\r\n\x1a\n" + b"".join(
        struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
        for kind, data in parts
    )
