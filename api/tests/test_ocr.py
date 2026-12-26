"""Scans and photos, read on our own server."""

import io
import re
from datetime import date

import pytest
from PIL import Image

from landswell.attachments.recognise import recognise
from landswell.documents.ocr import Read, as_code, read_pictures
from tests.attachment_papers import PAPERS, Paper
from tests.files_helpers import pdf_with, snapshot_of

TODAY = date(2026, 12, 26)


def _paper(name: str) -> Paper:
    return next(paper for paper in PAPERS if paper.name == name)


def _snapshot(text: str, *, lies: int = 0) -> Image.Image:
    return Image.open(io.BytesIO(snapshot_of(pdf_with(text), lies=lies)))


def _words(text: str) -> set[str]:
    return set(re.findall(r"\w{3,}", text.lower()))


@pytest.mark.parametrize("name", ["work-en.pdf", "tyotodistus.pdf", "Zeugnis.pdf", "intyg.pdf"])
def test_certificates_in_four_languages(name: str) -> None:
    paper = _paper(name)

    [read] = read_pictures([_snapshot(paper.text)])

    words = _words(paper.text)
    assert len(words & _words(read.text)) > 0.9 * len(words)
    # The name of the file is no help, as with most photos.
    found = recognise(read.text, "IMG_2031.jpg", (), TODAY, "Mira Lind")
    assert (found.kind, found.issuer, found.language) == (paper.kind, paper.issuer, paper.language)


def test_a_page_after_the_other() -> None:
    first = _paper("work-en.pdf").text

    pages = read_pictures([_snapshot(first, lies=90), _snapshot("Second page", lies=90)])

    assert [page.turn for page in pages] == [90, 90]
    assert pages[0].text.startswith("Saunavuoro Oy\n")
    assert pages[1].text == "Second page"


def test_a_page_that_has_to_stay_as_it_lies() -> None:
    upside_down = _snapshot(_paper("work-en.pdf").text, lies=180)

    assert read_pictures([upside_down], may_turn=False) == [Read()]


def test_where_the_words_are() -> None:
    [read] = read_pictures([_snapshot("One line\nAnother line with seven words in it")])
    start = read.text.index("line with")

    (box,) = read.places(start, start + len("line with"))
    whole = list(read.places(0, len(read.text)))

    left, top, right, bottom = box
    assert 0 < left < right < 0.6
    assert 0 < top < bottom < 0.2
    assert len(whole) == 2
    assert whole[0][3] < whole[1][3]


def test_pictures_without_words() -> None:
    white = Image.new("L", (1200, 1700), 255)
    grain = Image.effect_noise((1200, 1700), 90)

    assert read_pictures([white, grain]) == [Read(), Read()]


@pytest.mark.parametrize(
    ("word", "code"),
    [
        ("131052-308T", "131052-308T"),
        ("13I052-3O8T", "131052-308T"),
        ("(l31O52\u20133O8T)", "(131052-308T)"),
        ("I98507O9-9805", "19850709-9805"),
        ("131052A308T,", "131052A308T,"),
        # These are something else.
        ("Software", "Software"),
        ("2024\u20132025", "2024\u20132025"),
        ("BOOLEAN-GOOSE", "BOOLEAN-GOOSE"),
        ("+358401234567", "+358401234567"),
    ],
)
def test_digits_that_were_taken_for_letters(word: str, code: str) -> None:
    assert as_code(word) == code
    # Or the places on the page would be wrong.
    assert len(as_code(word)) == len(word)
