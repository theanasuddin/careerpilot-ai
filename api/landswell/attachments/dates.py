"""The dates in a certificate: when someone started and left, and when it was written."""

import re
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from itertools import pairwise

from landswell.reading.dates import MONTHS

_FINNISH_MONTHS = (
    *("tammi", "helmi", "maalis", "huhti", "touko", "kesä"),
    *("heinä", "elo", "syys", "loka", "marras", "joulu"),
)
_NAMES = "|".join(sorted(MONTHS, key=len, reverse=True))
_NAME = rf"(?:{_NAMES}|(?:{'|'.join(_FINNISH_MONTHS)})kuu\w{{0,4}})\b\.?"
_YEAR = r"(?:19|20)\d\d"
_TH = r"(?:st|nd|rd|th|\.)?"
_SIGN = r"\s?[./-]\s?"
_DATE = re.compile(
    rf"(?<![\w.,/])(?:"
    rf"(?P<y1>{_YEAR})-(?P<m1>\d\d)(?:-(?P<d1>\d\d))?|"
    rf"(?P<d2>\d{{1,2}}){_SIGN}(?P<m2>\d{{1,2}}){_SIGN}(?P<y2>{_YEAR})|"
    rf"(?P<m3>\d{{1,2}})\s?[./]\s?(?P<y3>{_YEAR})|"
    rf"(?:(?P<d4>\d{{1,2}}){_TH}\s?(?:day )?(?:of )?)?(?P<m4>{_NAME}),?\s(?P<y4>{_YEAR})|"
    rf"(?P<m5>{_NAME})\s(?P<d5>\d{{1,2}}){_TH},?\s(?P<y5>{_YEAR}))(?!\.?\d)",
    re.IGNORECASE,
)
# The first half of "1.8.-31.12.2024" and of "1 August to 31 December 2024" has no year.
_HALF = re.compile(
    rf"(?<![\w.,/-])(?:(?P<d2>\d{{1,2}})\.\s?(?P<m2>\d{{1,2}})\.|"
    rf"(?:(?P<d4>\d{{1,2}}){_TH}\s?(?:of )?)?(?P<m4>{_NAME})(?:\s(?P<d5>\d{{1,2}}){_TH})?)$",
    re.IGNORECASE,
)
_TO = re.compile(
    r",?\s*(?:-|\u2013|\u2014|to|until|till|through|and|bis(?: zum)?|"
    r"(?:fram )?till(?: och med)?|t\.?\s?o\.?\s?m\.?|och|ja|alkaen|lähtien)\s*(?:the\s)?",
    re.IGNORECASE,
)
_AT_ITS_END = re.compile(rf"{_TO.pattern}$", re.IGNORECASE)

_SINCE = re.compile(
    r"\b(?:since|from|as of|starting(?: on)?|start(?:ed)?(?: date| on| in)?|began(?: on| in)?|"
    r"joined(?: us)?(?: on| in)?|seit(?: dem)?|vom|ab|eintritt|från(?: och med)?|"
    r"fr\.?\s?o\.?\s?m\.?|sedan|började|alkoi|alkanut|alkaen|alkamispäivä|työsuhteen alku)"
    r"\W{0,3}(?:the )?$",
    re.IGNORECASE,
)
_SINCE_THEN = re.compile(r"\s?(?:alkaen|lähtien)\b", re.IGNORECASE)
_UNTIL = re.compile(
    r"\b(?:until|till|end(?:ed|s)?(?: date| on| in)?|left(?: us)?(?: on| in)?|last day|"
    r"bis(?: zum)?|austritt|endete?(?: am| zum)?|till och med|t\.?\s?o\.?\s?m\.?|slutade|upphörde|"
    r"päättyi|päättynyt|päättymispäivä|työsuhteen loppu)\W{0,3}(?:the )?$",
    re.IGNORECASE,
)
_UNTIL_THEN = re.compile(r"\s?(?:saakka|asti)\b", re.IGNORECASE)
_WRITTEN = re.compile(
    r"\b(?:date(?: of issue| issued)?|issued?(?: on| date)?|awarded(?: on)?|completed(?: on)?|"
    r"conferred(?: on)?|päiväys|pvm\.?|myönnetty|annettu|antopäivä|datum|utfärdat|utfärdad|"
    r"ausgestellt am|den)\W{0,3}$",
    re.IGNORECASE,
)
_RUNS_OUT = re.compile(
    r"\b(?:valid (?:until|through|thru|till)|expir(?:es|y|ation)(?: date| on)?|voimassa|"
    r"giltigt? till|gültig bis(?: zum)?|good through)\W{0,3}(?:\w+ )?$",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class Written:
    """A date in a text, from `start` to `end`: "2024-08-01", or "2024-08" without its day."""

    start: int
    end: int
    iso: str


@dataclass(frozen=True)
class Period:
    first: str
    # None when it still went on.
    last: str | None


def dates_in(text: str) -> list[Written]:
    found = [
        Written(date.start(), date.end(), iso)
        for date in _DATE.finditer(text)
        if (iso := _as_iso(date.groupdict()))
    ]
    result: list[Written] = []
    for later in found:
        # "1.8.-" right in front of "31.12.2024"
        if (to := _AT_ITS_END.search(text, max(0, later.start - 12), later.start)) and (
            half := _HALF.search(text[max(0, to.start() - 24) : to.start()])
        ):
            begins = max(0, to.start() - 24)
            named = half.groupdict()
            both = {"d2": named["d2"], "m2": named["m2"], "d4": named["d4"] or named["d5"]}
            both |= {"m4": named["m4"], "y2": later.iso[:4], "y4": later.iso[:4]}
            first = _as_iso(both)
            if first and first[:7] <= later.iso[:7]:
                result.append(Written(begins + half.start(), begins + half.end(), first))
        result.append(later)
    return result


def _as_iso(parts: dict[str, str | None]) -> str | None:
    for way in "12345":
        month, year = parts.get(f"m{way}"), parts.get(f"y{way}")
        if month and year:
            day = parts.get(f"d{way}")
            number = int(month) if month.isdigit() else _number_of(month)
            if way == "2" and number > 12 and day:
                # "05/31/2026" is from America.
                number, day = int(day), str(number)
            try:
                return date(int(year), number, int(day or 1)).isoformat()[: 10 if day else 7]
            except ValueError:
                return None
    return None


def _number_of(month: str) -> int:
    name = month.casefold().rstrip(".")
    if known := MONTHS.get(name):
        return known
    return next(
        number for number, stem in enumerate(_FINNISH_MONTHS, 1) if name.startswith(f"{stem}kuu")
    )


def period_in(text: str) -> Period | None:
    """When they worked there. The first period in the text counts, since that's what a
    certificate of employment begins with."""
    dates = dates_in(text)
    for first, second in pairwise(dates):
        between = text[first.end : second.start].replace("\n", " ")
        # "Elokuusta 2024 toukokuuhun 2026" has nothing in between.
        to = _TO.fullmatch(between) or (between == " " and "kuuhun" in text[second.start :][:14])
        if to and first.iso <= second.iso:
            return Period(first.iso, second.iso)
    since = next((each for each in dates if _begins(text, each)), None)
    if since is None:
        return None
    until = next((each for each in dates if _ends(text, each) and each.iso >= since.iso), None)
    return Period(since.iso, until.iso if until else None)


def _before(text: str, each: Written) -> str:
    return text[max(0, each.start - 40) : each.start]


def _begins(text: str, each: Written) -> bool:
    return bool(_SINCE.search(_before(text, each)) or _SINCE_THEN.match(text, each.end))


def _ends(text: str, each: Written) -> bool:
    return bool(_UNTIL.search(_before(text, each)) or _UNTIL_THEN.match(text, each.end))


def written_on(text: str, today: date) -> str | None:
    """The day it says it was written, or else the latest day in it that's over."""
    dates = [
        each
        for each in dates_in(text)
        if each.iso <= today.isoformat() and not _RUNS_OUT.search(_before(text, each))
    ]
    named = [each for each in dates if _WRITTEN.search(_before(text, each))]
    return _latest(named or dates)


def _latest(dates: Sequence[Written]) -> str | None:
    return max((each.iso for each in dates), default=None)
