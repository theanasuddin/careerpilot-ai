"""The pages of someone's certificates: what's on them, photos made into a PDF, pictures to look at,
copies in which something private is covered, and lighter copies of heavy scans.

A page with something covered becomes a picture. A black bar over a text would leave the text below
it, for anyone who copies it.
"""

import ctypes
import io
from collections import defaultdict
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from typing import Any

import pypdfium2 as pdfium
import pypdfium2.raw as pdfium_c
from PIL import Image, ImageDraw, ImageOps

from landswell.documents.extract import (
    MAX_PAGES,
    UnreadableFile,
    clean_text,
    is_garbled,
    made_with_tex,
    opened_pdf,
    pdfium_lock,
)
from landswell.documents.identity import PrivateKind, private_in
from landswell.documents.ocr import DOTS, Box, Read, read_pictures

# The long side of an A4 page, in the points of a PDF
_LONG_SIDE = 842
_COVERED_SCALE, _LIGHTER_SCALE = 200 / 72, 165 / 72
# A poster would fill our memory.
_MOST_DOTS = 12_000_000
_QUALITY = 82
# Bars reach a little beyond the letters.
_MARGIN = 0.003
# A page with fewer letters is a picture, or nearly empty. This many of those are read.
_FEW_LETTERS, _MOST_READ = 25, 8

# One of these many units is one side of a page.
_WHOLE = 100_000


@dataclass(frozen=True)
class Spot:
    """A place on a page, in parts of its width and height, from its top left corner."""

    page: int
    left: float
    top: float
    right: float
    bottom: float
    kind: PrivateKind | None = None


def is_under(spot: Spot, bars: Sequence[Spot]) -> bool:
    """Whether a bar covers it, but for a hair's breadth."""
    return any(
        bar.page == spot.page
        and bar.left <= spot.left + _MARGIN
        and bar.top <= spot.top + _MARGIN
        and bar.right >= spot.right - _MARGIN
        and bar.bottom >= spot.bottom - _MARGIN
        for bar in bars
    )


@dataclass(frozen=True)
class Look:
    pages: int
    # Empty when there are no words, or none that we can make out
    text: str
    # Where there's an identity code or a birth date, on pages that stand upright
    private: tuple[Spot, ...]
    # Whether it's signed digitally, which only the untouched file proves.
    signed: bool
    # Whether some of its words come from a picture, or all of it is one
    is_scan: bool
    # Whether there's nothing in it but pictures
    only_pictures: bool
    # How far each page has to be turned to stand upright, in degrees and clockwise
    turns: tuple[int, ...]


def look_through(pdf: bytes) -> Look:
    """What's in it, however little that is. Raises UnreadableFile."""
    texts: list[str] = []
    spots: list[list[Spot]] = []
    with opened_pdf(pdf) as document:
        document.init_forms()
        pages = len(document)
        if pages > MAX_PAGES * 3:
            raise UnreadableFile(
                f"This has {pages} pages. Take the ones that matter, up to {MAX_PAGES * 3}, and "
                "save them as a PDF of their own."
            )
        signed = pdfium_c.FPDF_GetSignatureCount(document) > 0
        with_tex = made_with_tex(document)
        for number in range(pages):
            page = _with_its_forms(document, number)
            words = page.get_textpage()
            text = words.get_text_bounded()
            texts.append(text)
            spots.append(list(_private_on(page, words, text, number)))
            words.close()
            page.close()
        if is_garbled("\n".join(texts)):
            texts, spots = [""] * pages, [[] for _ in range(pages)]
        silent = [
            number for number, text in enumerate(texts)
            if sum(map(str.isalpha, text)) < _FEW_LETTERS
        ]  # fmt: skip
        pictures = [_for_reading(document, number) for number in silent[:_MOST_READ]]
    turns = [0] * pages
    # What's signed stays as it is, even if it lies on its side.
    read = read_pictures(pictures, may_turn=not signed) if pictures else []
    from_pictures = [
        (number, page) for number, page in zip(silent, read, strict=False) if page.text
    ]
    for number, page in from_pictures:
        texts[number], turns[number] = page.text, page.turn
        spots[number] = list(_private_in_picture(page, number))
    return Look(
        pages,
        clean_text("\n".join(texts), with_tex=with_tex),
        tuple(spot for page in spots for spot in page),
        signed,
        is_scan=bool(from_pictures) or len(silent) == pages,
        only_pictures=len(silent) == pages,
        turns=tuple(turns),
    )


def _for_reading(document: Any, number: int) -> Image.Image:
    page = document[number]
    shown = _drawn(page, DOTS / max(page.get_size())).convert("L")
    page.close()
    return shown


def _with_its_forms(document: Any, number: int) -> Any:
    """What someone filled in becomes part of the page, so that it's read and covered, too."""
    page = document[number]
    if pdfium_c.FPDFPage_Flatten(page, pdfium_c.FLAT_NORMALDISPLAY) == pdfium_c.FLATTEN_SUCCESS:
        page.close()
        page = document[number]
    return page


def _private_on(page: Any, words: Any, text: str, number: int) -> Iterator[Spot]:
    seen: set[tuple[PrivateKind, str]] = set()
    text = text.replace("\r", "\n")
    for found in private_in(text):
        for part in filter(None, map(str.strip, text[found.start : found.end].split("\n"))):
            if (found.kind, part) in seen:
                continue
            seen.add((found.kind, part))
            search = words.search(part, match_case=True)
            while (place := search.get_next()) is not None:
                for index in range(words.count_rects(*place)):
                    left, bottom, right, top = words.get_rect(index)
                    yield _spot(page, number, (left, top), (right, bottom), found.kind)
            search.close()


def _private_in_picture(page: Read, number: int) -> Iterator[Spot]:
    for found in private_in(page.text):
        for box in page.places(found.start, found.end):
            yield _with_margin(box, number, found.kind)


def _spot(
    page: Any,
    number: int,
    first: tuple[float, float],
    second: tuple[float, float],
    kind: PrivateKind,
) -> Spot:
    """From the page's own measures, which can be turned or cut, to what people see."""
    corners: list[tuple[float, float]] = []
    for x, y in (first, second):
        across, down = ctypes.c_int(), ctypes.c_int()
        pdfium_c.FPDF_PageToDevice(
            page, 0, 0, _WHOLE, _WHOLE, 0, x, y, ctypes.byref(across), ctypes.byref(down)
        )
        corners.append((across.value / _WHOLE, down.value / _WHOLE))
    (x1, y1), (x2, y2) = corners
    return _with_margin((min(x1, x2), min(y1, y2), max(x1, x2), max(y1, y2)), number, kind)


def _with_margin(box: Box, number: int, kind: PrivateKind) -> Spot:
    left, top, right, bottom = box
    return Spot(
        page=number,
        left=round(max(0.0, left - _MARGIN), 4),
        top=round(max(0.0, top - _MARGIN), 4),
        right=round(min(1.0, right + _MARGIN), 4),
        bottom=round(min(1.0, bottom + _MARGIN), 4),
        kind=kind,
    )


# Pictures


def picture(pdf: bytes, number: int, width: int, spots: Sequence[Spot] = ()) -> bytes:
    """One page as a JPEG, with bars over these places. Raises IndexError."""
    with opened_pdf(pdf) as document:
        if not 0 <= number < len(document):
            raise IndexError(number)
        document.init_forms()
        page = document[number]
        shown = _drawn(page, width / page.get_width())
    return _as_jpeg(_with_bars(shown, [spot for spot in spots if spot.page == number]))


def _with_bars(shown: Image.Image, spots: Sequence[Spot]) -> Image.Image:
    pencil = ImageDraw.Draw(shown)
    wide, high = shown.size
    for spot in spots:
        box = (spot.left * wide, spot.top * high, spot.right * wide, spot.bottom * high)
        pencil.rectangle(box, fill="black")
    return shown


def _drawn(page: Any, scale: float) -> Image.Image:
    width, height = page.get_size()
    scale = min(scale, (_MOST_DOTS / (width * height)) ** 0.5)
    return page.render(scale=scale, rev_byteorder=True).to_pil().convert("RGB")


def _as_jpeg(shown: Image.Image, quality: int = _QUALITY) -> bytes:
    file = io.BytesIO()
    if not _has_colours(shown):
        shown = shown.convert("L")
    shown.save(file, "JPEG", quality=quality, optimize=True)
    return file.getvalue()


def _has_colours(shown: Image.Image) -> bool:
    small = shown.resize((64, 64)).convert("HSV").getchannel("S")
    return sum(small.histogram()[40:]) > 8


# New documents


def from_photos(photos: Sequence[bytes]) -> bytes:
    """Each on a page of its own shape, as large as a sheet of paper. What a phone writes into a
    photo, such as where it was taken, is left out. Raises UnreadableFile."""
    return _pdf_of([_photo(photo) for photo in photos])


def _photo(data: bytes) -> bytes:
    try:
        shown = Image.open(io.BytesIO(data), formats=("JPEG", "PNG", "WEBP"))
        if shown.width * shown.height > 60_000_000:
            raise UnreadableFile("This photo is too large. Take it again with fewer megapixels.")
        shown.load()
    except (OSError, SyntaxError, ValueError, Image.DecompressionBombError) as exc:
        raise UnreadableFile(
            "We couldn't open this photo. Save it as a JPEG or take it again."
        ) from exc
    turned = ImageOps.exif_transpose(shown).convert("RGB")
    turned.thumbnail((DOTS, DOTS), Image.Resampling.LANCZOS)
    return _as_jpeg(turned)


def _pdf_of(pictures: Sequence[bytes]) -> bytes:
    file = io.BytesIO()
    with pdfium_lock, pdfium.PdfDocument.new() as document:
        for each in pictures:
            with Image.open(io.BytesIO(each)) as shown:
                scale = _LONG_SIDE / max(shown.size)
                size = shown.width * scale, shown.height * scale
            _add(document, each, size, len(document))
        document.save(file)
    return file.getvalue()


def _add(document: Any, jpeg: bytes, size: tuple[float, float], place: int) -> None:
    shown = pdfium.PdfImage.new(document)
    shown.load_jpeg(io.BytesIO(jpeg), inline=True)
    shown.set_matrix(pdfium.PdfMatrix().scale(*size))
    page = document.new_page(*size, index=place)
    page.insert_obj(shown)
    page.gen_content()
    page.close()


def upright(pdf: bytes, turns: Sequence[int]) -> bytes:
    """The same pages, turned so that nobody has to tilt their head."""
    file = io.BytesIO()
    with opened_pdf(pdf) as document:
        for number, turn in enumerate(turns):
            page = document[number]
            page.set_rotation((page.get_rotation() + turn) % 360)
            page.close()
        document.save(file)
    return file.getvalue()


def covered(pdf: bytes, spots: Sequence[Spot]) -> bytes:
    """A copy with a bar over each of them. The other pages stay as they are."""
    by_page: dict[int, list[Spot]] = defaultdict(list)
    for spot in spots:
        by_page[spot.page].append(spot)
    file = io.BytesIO()
    with opened_pdf(pdf) as document:
        document.init_forms()
        with pdfium.PdfDocument.new() as copy:
            for number in range(len(document)):
                if number not in by_page:
                    copy.import_pages(document, [number])
                    continue
                page = document[number]
                shown = _with_bars(_drawn(page, _COVERED_SCALE), by_page[number])
                _add(copy, _as_jpeg(shown, 88), page.get_size(), number)
                page.close()
            copy.save(file)
    return file.getvalue()


def lighter(pdf: bytes) -> bytes:
    """A heavy scan with fewer dots, or the same file when that doesn't save much."""
    with opened_pdf(pdf) as document:
        document.init_forms()
        pages: list[tuple[bytes, tuple[float, float]]] = []
        for page in document:
            pages.append((_as_jpeg(_drawn(page, _LIGHTER_SCALE), 74), page.get_size()))
            page.close()
        file = io.BytesIO()
        with pdfium.PdfDocument.new() as copy:
            for number, (jpeg, size) in enumerate(pages):
                _add(copy, jpeg, size, number)
            copy.save(file)
    light = file.getvalue()
    return light if len(light) < 0.7 * len(pdf) else pdf
