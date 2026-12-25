"""The last day to apply for a job, when its ad names one.

Ads say it in many ways: "Applications close on 7 January", "Send us your CV by January 6th, 2027",
"Hakuaika päättyy 31.1.2027". They also have dates for other things, such as when interviews
begin, so a date only counts when the words right before it say "until then".
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, timedelta

from landswell.reading.blocks import Block
from landswell.reading.dates import NamedDay, days_in

# Nobody plans further ahead than this. A date without a year that's later belongs to
# something else, or the ad is from another year.
FURTHEST = timedelta(days=200)
# "No later than 6 January 2026" in an ad from December 2026 has last year's number in it.
SLIP = timedelta(days=100)
# An ad can be a few days older than the day we have for it.
_BEFORE_LISTED = timedelta(days=7)
MAX_TEXT = 200


@dataclass(frozen=True)
class Closing:
    on: date
    # The ad's own words.
    text: str


_WEEKDAY = (
    r"(?:(?:mon|tues|wednes|thurs|fri|satur|sun)day|(?:maanantai|tiistai|keskiviikko|torstai|"
    r"perjantai|lauantai|sunnuntai)\w*|(?:mån|tis|ons|tors|fre|lör|sön)dag\w*)"
)
# What's right before the date, up to the date itself.
_UNTIL = re.compile(
    r"(?:"
    r"\b(?:by|until|till|before|no(?:t)? later than|on or before|"
    r"(?:deadline|closing date)(?: (?:for|to) [\w ]{3,24}?)?(?: is)?|clos(?:e|es|ing)|ends?|"
    r"last (?:day|date) (?:to|for|of) [\w ]{3,24}?(?: is)?|"
    r"päättyy|viimeistään|hakuaika|"
    r"senast|senest|spätestens|ansök(?:an|ningar)? sista dag|"
    r"sista (?:ansöknings)?dag(?:en)?(?: (?:är|att \w+))?|"
    r"(?:ansøgnings|søknads)frist(?:en)?(?: er)?|bewerbungsfrist(?: ist)?|bis(?: zum)?)"
    r")\s*:?\s*(?:on\s+|the\s+|den\s+|am\s+|end of\s+)*(?:" + _WEEKDAY + r",?\s*)?"
    r"(?:the\s+|den\s+)?$",
    re.IGNORECASE,
)
# "Hakuaika 7.1.-31.1.2027", "Application period: 7 January to 31 January"
_PERIOD = re.compile(
    r"\b(?:hakuaika|haku|application period|ansökningsperiod\w*)\b[^.;]{0,24}?\d[\w. ]{0,20}?\s*"
    r"(?:-|\u2013|\u2014|\bto\b|\btill\b)\s*$",
    re.IGNORECASE,
)
# Finnish says it after the date, or in the date itself ("helmikuun loppuun"), and English can:
# "on 31 January at the latest".
_THEN = re.compile(
    r"^\s*(?:klo\s+[\d.:]+\s*)?(?:mennessä|asti|saakka|at the (?:very )?latest)\b", re.IGNORECASE
)
_NOT_THEN = re.compile(
    r"^\s*(?:(?:alkaen|lähtien|jälkeen|onwards?)\b|(?:-|\u2013|\u2014|to\b)\s*\d)", re.IGNORECASE
)
_ABOUT_APPLYING = re.compile(
    r"\b(?:appl(?:y|ies|ying|ications?)|deadline|closing date|cv|r[ée]sum[ée]|hakemu\w*|"
    r"hakuai\w*|hae|haku|ansök\w*|sök|ansøg\w*|søk\w*|bew[ei]rb\w*|lebenslauf|"
    r"(?:send|write to|email) (?:us|me|it|your))\b",
    re.IGNORECASE,
)
# "We review applications and get back to you by 15 January"
_THEIR_PART = re.compile(
    r"\b(?:we(?:'ll| will)? \w+|review\w*|get back|respon\w+|reply|heard? (?:back|from)|contact\w*|"
    r"interview\w*|decision|start\w*|begin\w*|käsittel\w+|vastaa\w*|aloit\w+|alamme|"
    r"haastattel\w+|återkom\w*|intervju\w*)\b",
    re.IGNORECASE,
)
# "31. Januar" is one date.
_SENTENCE = re.compile(r"(?<=[.!?])(?<!\b\d\.)(?<!\b\d\d\.)(?<!e\.g\.)\s+(?=[A-ZÄÖÅ\u2022])")
# A quick look first, because few ads name a day.
_WORTH_A_LOOK = re.compile(r"\d|\bend of\b|\bloppuun\b", re.IGNORECASE)


def read_closing(blocks: Sequence[Block], listed: date) -> Closing | None:
    """`listed` is the day the ad came out, for the dates that leave out the year."""
    for text in _pieces(blocks):
        if closing := _closing(text, listed):
            return closing
    return None


def closing_day(said: str, listed: date) -> date | None:
    """The day in a field for it: "31.1.2027 klo 16", or a whole period, "7.1.-31.1.2027"."""
    last = max(days_in(said), key=lambda named: named.start, default=None)
    if last is None:
        return None
    return last.in_year(last.year) if last.year else _day(last, listed)


def _pieces(blocks: Sequence[Block]) -> list[str]:
    """The sentences of an ad. "Application deadline" as a heading goes with what's under it."""
    pieces: list[str] = []
    heading = ""
    for block in blocks:
        if block.kind == "heading":
            pieces.append(block.text)
            heading = block.text.rstrip(":")
            continue
        sentences = _SENTENCE.split(block.text)
        if heading and _ABOUT_APPLYING.search(heading) and len(sentences[0]) < 40:
            pieces.append(f"{heading}: {sentences[0]}")
        pieces += sentences
        heading = ""
    return [piece for piece in pieces if _WORTH_A_LOOK.search(piece)]


def _closing(text: str, listed: date) -> Closing | None:
    applying = [word.end() for word in _ABOUT_APPLYING.finditer(text)]
    if not applying:
        return None
    for named in days_in(text):
        before, after = text[: named.start], text[named.end :]
        says_until = (
            _UNTIL.search(before)
            or _PERIOD.search(before)
            or _THEN.match(after)
            or text[: named.end].endswith("loppuun")
        )
        if not says_until or _NOT_THEN.match(after):
            continue
        # "Send your application by" is for the reader, and "we'll get back to you by" isn't.
        asked = max((end for end in applying if end <= len(before)), default=0)
        if _THEIR_PART.search(before, asked):
            continue
        if on := _day(named, listed):
            return Closing(on, _shorten(text.strip()))
    return None


def _day(named: NamedDay, listed: date) -> date | None:
    if named.year:
        on = named.in_year(named.year)
        if on is None or on >= listed - _BEFORE_LISTED:
            return on
        # They forgot to change the year, or the whole line.
        later = named.in_year(listed.year)
        if later and later < listed:
            later = named.in_year(listed.year + 1)
        return later if later and later - listed <= SLIP else None
    for candidate in (listed.year, listed.year + 1):
        on = named.in_year(candidate)
        if on and on >= listed - _BEFORE_LISTED:
            return on if on - listed <= FURTHEST else None
    return None


def _shorten(text: str) -> str:
    if len(text) <= MAX_TEXT:
        return text
    return text[: MAX_TEXT - 1].rsplit(" ", 1)[0].rstrip(",;:") + "\u2026"
