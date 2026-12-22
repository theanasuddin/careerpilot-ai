"""Plain words from what a model wrote: no bold, no links, no dashes."""

import re

_MARKS = re.compile(r"\*\*|__|`|\u3010[^\u3011]*\u3011")
# Hyphens that don't break, spaces that don't either, and curly apostrophes.
_PLAIN = str.maketrans({"\u2011": "-", "\u00a0": " ", "\u202f": " ", "\u2019": "'", "\u2018": "'"})
_LINK = re.compile(r"https?://\S*|www\.\S+|[\w.+-]+@[\w-]+\.\w[\w.]*|\]\([^)]*\)", re.IGNORECASE)


def has_link(text: str) -> bool:
    return _LINK.search(text) is not None


def without_marks(text: str) -> str:
    text = _MARKS.sub("", text).translate(_PLAIN)
    # "3-5 years" keeps its dash.
    text = re.sub(r"(?<=\d)\s?[\u2013\u2014]\s?(?=\d)", "-", text)
    for dash in (" \u2014 ", "\u2014", " \u2013 ", "\u2013", " - "):
        text = text.replace(dash, ", ")
    return re.sub(r",\s*,", ",", text)


def tidy_line(text: str, room: int) -> str:
    """One line of plain words, cut at a word."""
    text = " ".join(without_marks(text).split())
    return text if len(text) <= room else text[: room - 1].rsplit(" ", 1)[0] + "\u2026"
