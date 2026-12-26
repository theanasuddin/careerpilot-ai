"""What a language test shows, as a level from A1 to C2.

Some tests write the level down. For the others there's a table: YKI's 1 to 6 are A1 to C2
(University of Helsinki), IELTS by its own comparison, TOEFL by the one that ETS made for its new
scale in 2026, Duolingo by the one it has from CIOL. PTE's levels overlap, so its scores say
nothing here.
"""

import re
from dataclasses import dataclass

from landswell.profile.shapes import LanguageLevel

_LEVELS: tuple[LanguageLevel, ...] = ("a1", "a2", "b1", "b2", "c1", "c2")
# From this score on, the best first
type _Scale = tuple[tuple[float, LanguageLevel], ...]
_IELTS: _Scale = ((8.5, "c2"), (7.0, "c1"), (5.5, "b2"), (4.0, "b1"))
_TOEFL: _Scale = (
    *((6.0, "c2"), (5.0, "c1"), (4.0, "b2"), (3.0, "b1"), (2.0, "a2")),
)  # fmt: skip
_OLD_TOEFL: _Scale = ((114, "c2"), (95, "c1"), (72, "b2"), (44, "b1"), (24, "a2"))
_DUOLINGO: _Scale = ((155, "c2"), (130, "c1"), (100, "b2"), (60, "b1"))

_WRITTEN = re.compile(r"(?<![\w-])([ABC][12])(?:[.,]\d|\+)?(?![\w-])")
_OVERALL = re.compile(
    r"\b(?:overall|total|general level|yleisarvio|kokonais\w*|gesamt\w*|helhet\w*|sammanfatt\w*)",
    re.IGNORECASE,
)
_LABEL = re.compile(
    r"(?:level|cefr|cef|ger|gers|niveau|stufe|nivå|taso\w*|zertifikat|certificate|exam)"
    r"\W{0,4}(?:\w+\W+){0,3}$",
    re.IGNORECASE,
)
_SCORE = re.compile(r"\b(?:overall|total)\b[a-z ]{0,20}\W{0,4}(\d{1,3}(?:[.,]\d)?)", re.IGNORECASE)
_YKI_OVERALL = re.compile(
    r"\b(?:yleisarvio|taitotaso|helhetsbedömning|overall)\D{0,15}([1-6])\b", re.IGNORECASE
)
_YKI_PART = re.compile(
    r"\b(?:ymmärtäminen|kirjoittaminen|puhuminen|comprehension|understanding|writing|speaking|"
    r"hörförståelse|läsförståelse|skriva|tala)\W{1,3}([1-6])\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class Shown:
    level: LanguageLevel
    # Where in the text it stands
    at: int


def level_shown(text: str) -> Shown | None:
    """None when it doesn't say, or says it in a way that we don't know."""
    return _written(text) or _from_a_score(text)


def _written(text: str) -> Shown | None:
    there = list(_WRITTEN.finditer(text))
    # Someone explains the whole scale.
    if len({each[1] for each in there}) >= 5:
        there = [each for each in there if _LABEL.search(text[: each.start()][-40:])]
    overall = [each for each in there if _OVERALL.search(_line_up_to(text, each.start()))]
    labelled = [each for each in there if _LABEL.search(text[: each.start()][-40:])]
    for some in (overall, labelled, there):
        if some and len({each[1] for each in some}) <= 3:
            # Speaking can be weaker than reading, and the weakest is what holds everywhere.
            lowest = min(some, key=lambda each: each[1])
            return Shown(_level(lowest[1].lower()), lowest.start())
    return None


def _level(name: str) -> LanguageLevel:
    return next(level for level in _LEVELS if level == name)


def _line_up_to(text: str, end: int) -> str:
    return text[text.rfind("\n", 0, end) + 1 : end]


def _from_a_score(text: str) -> Shown | None:
    if re.search(r"\bYKI\b|\bkielitutkin|national certificate|språkexam", text, re.IGNORECASE):
        found = list(_YKI_OVERALL.finditer(text)) or list(_YKI_PART.finditer(text))
        if not found:
            return None
        lowest = min(found, key=lambda each: each[1])
        return Shown(_LEVELS[int(lowest[1]) - 1], lowest.start())
    if (total := _SCORE.search(text)) is None:
        return None
    score = float(total[1].replace(",", "."))
    scale: _Scale
    if re.search(r"\bIELTS\b", text):
        scale = _IELTS
    elif re.search(r"\bTOEFL\b", text):
        scale = _TOEFL if score <= _TOEFL[0][0] else _OLD_TOEFL
    elif re.search(r"\bDuolingo\b", text, re.IGNORECASE):
        scale = _DUOLINGO
    else:
        return None
    for least, level in scale:
        if score >= least:
            return Shown(level, total.start())
    return None
