"""Plain words from what a model wrote: no bold, no links, no dashes, no line numbers, and dates
the way people write them in Europe."""

import re

_MARKS = re.compile(r"\*\*|__|`|\u3010[^\u3011]*\u3011")
# Hyphens that don't break, spaces that don't either, and curly apostrophes.
_PLAIN = str.maketrans({"\u2011": "-", "\u00a0": " ", "\u202f": " ", "\u2019": "'", "\u2018": "'"})
_LINK = re.compile(
    r"https?://\S*|www\.\S+|(?<![\w.+-])[\w.+-]++@[\w-]++\.\w[\w.]*|\]\([^)]*\)", re.IGNORECASE
)
# "(ad 3)" or "[lines 3, 4]", which some models add to a sentence.
_CITED = re.compile(
    r"(?<!\s)\s*+[(\[](?:(?:ad|profile|lines?|and|[,;&]|\d{1,2})\s*)+[)\]]", re.IGNORECASE
)

_MONTH = (
    "(January|February|March|April|May|June|July|August|September|October|November|December"
    r"|(?:Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sept|Sep|Oct|Nov|Dec)\b\.?)"
)
_DAY = r"(\d{1,2})(?:st|nd|rd|th)?"
# "January 3, 2027". Without a year it needs a word before it, because "In May 2 people joined"
# has no date in it.
_AMERICAN = re.compile(
    rf"\b(?:{_MONTH} {_DAY},? (\d{{4}})|(by|on|until|before|after|from|since|to) {_MONTH} {_DAY})"
    r"(?![\w:]|,? \d)"
)

# "A MSc", which is said "an em-es-see".
_SAID_WITH_AN = "MSc|MBA|MA|LLM|ML|NLP|API|AI|ETL|ELT|HTML|HTTP|SDK|SSH|XML|IDE|AWS|IoT"
_A_BEFORE = re.compile(rf"\b([Aa])(?= (?:{_SAID_WITH_AN})\b)")


def has_link(text: str) -> bool:
    return _LINK.search(text) is not None


def links_in(text: str) -> list[str]:
    return _LINK.findall(text)


def without_marks(text: str) -> str:
    text = _MARKS.sub("", text).translate(_PLAIN)
    # "3-5 years" keeps its dash.
    text = re.sub(r"(?<=\d)\s?[\u2013\u2014]\s?(?=\d)", "-", text)
    for dash in (" \u2014 ", "\u2014", " \u2013 ", "\u2013", " - "):
        text = text.replace(dash, ", ")
    text = _AMERICAN.sub(_day_first, text)
    return _A_BEFORE.sub(r"\1n", re.sub(r",\s*,", ",", text))


def _day_first(date: re.Match[str]) -> str:
    month, day, year, before, its_month, its_day = date.groups()
    if year:
        return f"{int(day)} {month.rstrip('.')} {year}"
    return f"{before} {int(its_day)} {its_month.rstrip('.')}"


def tidy_line(text: str, room: int) -> str:
    """One line of plain words, cut at a word."""
    text = " ".join(without_marks(text).split())
    return text if len(text) <= room else text[: room - 1].rsplit(" ", 1)[0] + "\u2026"


def tidy_sentence(text: str) -> str:
    """A sentence with a capital at the start and a full stop at the end."""
    text = " ".join(without_marks(_CITED.sub("", text)).split())
    if text and text[-1] not in ".!?":
        text += "."
    return text[:1].upper() + text[1:]
