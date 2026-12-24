"""A signature that someone drew: what counts as one, and where it goes at the end of a letter."""

import struct
import uuid
import zlib
from dataclasses import replace
from datetime import date
from io import BytesIO
from typing import Any

import httpx
import pypdfium2 as pdfium
import pypdfium2.raw as pdfium_c
import pytest
from docx import Document
from fastapi import FastAPI
from pydantic import ValidationError
from sqlalchemy import func, select

from careerpilot.db.models import Signature
from careerpilot.demo.story import SIGNATURE
from careerpilot.documents.extract import extract
from careerpilot.typeset.design import STYLES, StyleName
from careerpilot.typeset.example import example_cv, example_letter
from careerpilot.typeset.fit import fit
from careerpilot.typeset.ink import MOST_NUMBERS, Ink
from careerpilot.typeset.pages import signature
from careerpilot.typeset.paper import Paper
from careerpilot.typeset.word import as_word
from tests.conftest import TokenFactory, auth
from tests.letter_helpers import Letters, code

TODAY = date(2026, 12, 24)
SIGNED = replace(example_letter(TODAY), ink=SIGNATURE)
CENTIMETRE = 72 / 2.54
SQUARE = {"width": 800, "height": 600, "shapes": [[0, 0, 800, 0, 800, 600, 0, 600]]}
# With a hole in it, which goes round the other way.
FRAME = Ink.model_validate(
    {**SQUARE, "shapes": [*SQUARE["shapes"], [200, 200, 200, 400, 600, 400, 600, 200]]}
)


@pytest.mark.parametrize(
    "wrong",
    [
        {"shapes": []},
        {"shapes": [[0, 0, 800, 600]]},
        {"shapes": [[0, 0, 800, 0, 800, 600, 0]]},
        {"shapes": [[0, 0, 801, 0, 800, 600]]},
        {"shapes": [[0, 0, 800, 0, 800, 601]]},
        {"shapes": [[0, 0, 800, -1, 800, 600]]},
        {"shapes": [[0, 0, 800, 0, 800, 600.5]]},
        {"shapes": [[0, 0, 800, 0, 800, 600]] * 301},
        {"shapes": [[1, 2] * (MOST_NUMBERS // 2 + 1)]},
        {"width": 4001},
        {"height": 0},
    ],
)
def test_what_is_no_signature(wrong: dict[str, Any]) -> None:
    assert Ink.model_validate(SQUARE)
    with pytest.raises(ValidationError):
        Ink.model_validate(SQUARE | wrong)


def test_a_small_one_stays_small() -> None:
    # 4,000 steps are 6 cm.
    assert Ink.model_validate(SQUARE).size == pytest.approx((1.2, 0.9))

    def as_large_as(width: int, height: int) -> Ink:
        return Ink(width=width, height=height, shapes=((0, 0, width, 0, width, height),))

    # Even the largest leaves room for the letter.
    assert as_large_as(4000, 400).size == pytest.approx((5.5, 0.55))
    assert as_large_as(3000, 1500).size == pytest.approx((3, 1.5))


def drawings(pdf: bytes) -> tuple[list[tuple[float, ...]], Any]:
    """Where everything is that's as high as a signature, and where the last words are."""
    with pdfium.PdfDocument(pdf) as document:
        page = document[0]
        found = [each.get_bounds() for each in page.get_objects([pdfium_c.FPDF_PAGEOBJ_PATH])]
        text = page.get_textpage()
        at: dict[str, tuple[float, ...]] = {}
        for words in ("Best regards,", "Mira Lind"):
            search = text.search(words)
            while place := search.get_next():
                at[words] = text.get_charbox(place[0])
    return [each for each in found if each[3] - each[1] > 20], at


@pytest.mark.parametrize("style", STYLES)
async def test_it_stands_above_the_name(style: StyleName) -> None:
    printed = (await fit(SIGNED, replace(STYLES[style], signature=True))).printed
    [(left, bottom, right, top)], at = drawings(printed.pdf)
    wide, high = SIGNATURE.size
    assert right - left == pytest.approx(wide * CENTIMETRE, abs=0.1)
    assert top - bottom == pytest.approx(high * CENTIMETRE, abs=0.1)
    goodbye, name = at["Best regards,"], at["Mira Lind"]
    # It begins where the lines begin, under one and above the other.
    assert left == pytest.approx(name[0], abs=1)
    assert name[3] + 2 < bottom and top + 2 < goodbye[1]
    # The text is the same as without it.
    plain = (await fit(replace(SIGNED, ink=None), STYLES[style])).printed.pdf
    assert extract(printed.pdf).text == extract(plain).text


async def test_only_where_they_want_it() -> None:
    design = STYLES["classic"]
    assert drawings((await fit(SIGNED, design)).printed.pdf)[0] == []
    room = await fit(replace(SIGNED, ink=None), replace(design, signature=True))
    assert drawings(room.printed.pdf)[0] == []
    cv = await fit(example_cv(TODAY), replace(design, signature=True))
    assert r"\cvsignature" not in cv.tex
    # A letter that ends without a goodbye has no place for it.
    short = replace(SIGNED, text="Dear team,\n\nI like boats.")
    assert drawings((await fit(short, replace(design, signature=True))).printed.pdf)[0] == []


def dots(png: bytes) -> list[bytes]:
    """How much ink there is on every dot, row by row."""
    assert png.startswith(b"\x89PNG")
    width, height, depth, kind = struct.unpack(">IIBB", png[16:26])
    # A shade and how solid it is.
    assert (depth, kind) == (8, 4)
    [size] = struct.unpack(">I", png[33:37])
    rows = zlib.decompress(png[41 : 41 + size])
    length = 1 + 2 * width
    found = [rows[row * length : (row + 1) * length] for row in range(height)]
    assert not any(any(row[1::2]) for row in found)
    return [row[2::2] for row in found]


def test_the_picture_for_word() -> None:
    rows = dots(signature(FRAME))
    # 1.2 cm by 0.9 at 236 dots a centimetre, clear in the middle and beside it.
    assert (len(rows[0]), len(rows)) == (pytest.approx(283, abs=1), pytest.approx(212, abs=1))
    assert {rows[106][at] for at in (10, 40, 250)} == {255}
    assert {rows[106][at] for at in (90, 140, 200)} == {0}


async def test_the_inside_of_a_loop_stays_empty() -> None:
    letter = replace(SIGNED, ink=FRAME)
    printed = (await fit(letter, replace(STYLES["classic"], signature=True))).printed
    [(left, bottom, right, top)], _ = drawings(printed.pdf)
    with pdfium.PdfDocument(printed.pdf) as document:
        page = document[0]
        drawn, height = page.render(grayscale=True), page.get_height()

        def shade(x: float, y: float) -> int:
            return drawn.buffer[int(height - y) * drawn.stride + int(x)]

        middle = (bottom + top) / 2
        assert shade((left + right) / 2, middle) == 255
        assert shade(left + 4, middle) == shade(right - 4, middle) == 0


def word(paper: Paper, signed: bool = True) -> Any:
    return Document(BytesIO(as_word(paper, replace(STYLES["pilot"], signature=signed))))


def test_in_a_word_file() -> None:
    letter = word(SIGNED)
    *_, goodbye, line, name = letter.paragraphs
    assert (goodbye.text, line.text, name.text) == ("Best regards,", "", "Mira Lind")
    [picture] = letter.inline_shapes
    assert picture.width.cm == pytest.approx(SIGNATURE.size[0], abs=0.01)
    assert picture.height.cm == pytest.approx(SIGNATURE.size[1], abs=0.02)
    assert picture._inline.docPr.get("descr") == "Signature of Mira Lind"
    assert not word(SIGNED, signed=False).inline_shapes
    assert not word(replace(SIGNED, ink=None)).inline_shapes


# The API

LETTER = "Dear Acme team,\n\nI like boats.\n\nKind regards,\nTest Person"


@pytest.mark.db
@pytest.mark.usefixtures("db")
async def test_drawing_one(
    app: FastAPI, client: httpx.AsyncClient, make_token: TokenFactory
) -> None:
    me, other = (Letters(client, auth(make_token(user_id=uuid.uuid4()))) for _ in range(2))

    async def drawn(show: str = "letter") -> bool:
        preview = await me.done(
            "POST", "/design/preview", choices={"signature": True}, show=show, application=None
        )
        return preview["pages"][0] != blank[show]

    assert (await me.done("GET", "/design"))["signature"] is None
    blank = {
        show: (await me.done("POST", "/design/preview", choices={"signature": True}, show=show))[
            "pages"
        ][0]
        for show in ("letter", "cv")
    }

    assert await me.done("PUT", "/design/signature", **SQUARE) == SQUARE
    assert (await me.done("GET", "/design"))["signature"] == SQUARE
    assert (await other.done("GET", "/design"))["signature"] is None
    # Someone who has no letter yet sees it at the end of the made-up one.
    assert await drawn() and not await drawn("cv")

    wrong = await me.ask("PUT", "/design/signature", **(SQUARE | {"width": 10}))
    assert code(wrong) == (422, "invalid_input")
    another = SQUARE | {"shapes": [[0, 0, 800, 0, 800, 600]]}
    await me.done("PUT", "/design/signature", **another)
    assert (await me.done("GET", "/me/export"))["signatures"][0]["ink"] == another

    for _ in range(2):
        assert (await me.ask("DELETE", "/design/signature")).status_code == 204
    assert (await me.done("GET", "/design"))["signature"] is None and not await drawn()
    async with app.state.sessionmaker() as session:
        assert await session.scalar(select(func.count()).select_from(Signature)) == 0
