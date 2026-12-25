"""Which degree an ad asks for, and which one someone has."""

import re
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Literal

Degree = Literal["any", "bachelor", "master", "doctor"]

DEGREES: tuple[Degree, ...] = ("any", "bachelor", "master", "doctor")

_LEVELS: tuple[tuple[Degree, re.Pattern[str]], ...] = (
    (
        "bachelor",
        re.compile(
            r"\bbachelor\w*|\bb\.?\s?(?:sc|eng|tech|a)\b\.?|(?-i:\bBS\b)|"
            r"\bundergraduate degree|\bamk\b|"
            r"\bkandidaat\w*|\balem(?:pi|man) korkeakoulu\w*|\bkandidatexamen|"
            r"\bhögskoleingenjör\w*",
            re.IGNORECASE,
        ),
    ),
    (
        "master",
        re.compile(
            r"\bmaster['\u2019]?s\b|\bmaster (?:of|in|degree|level|thesis)\b|\bm\.?\s?sc\b\.?|"
            r"(?-i:\bMS\b)(?= (?:or|in|degree)|,|/)|\bm\.?eng\b|\bdiplomi-?insinööri\w*|"
            r"\bmaisteri\w*|\bylem(?:pi|män) korkeakoulu\w*|\bcivilingenjör\w*|"
            r"\bmasterexamen|\bkandidatgrad|\bgraduate degree",
            re.IGNORECASE,
        ),
    ),
    (
        "doctor",
        re.compile(
            r"\bph\.?\s?d\b\.?|\bdoctora(?:te|l)\b|\bdoctor of\b|\btohtori\w*|\bdoktors?\w*",
            re.IGNORECASE,
        ),
    ),
)
_SOME_DEGREE = re.compile(
    # Not "a high degree of ownership".
    r"\bdegree\b(?! of (?!science|engineering|arts))|"
    r"\b(?:university|college|higher|academic) (?:studies|education|background)\b|"
    r"\b(?:relevant|formal|technical) education\b|\beducation(?:al background)? in\b|"
    r"\bstud(?:ies|ying) (?:in|towards)\b|\b\w*tutkin(?:to|non)\b|\bkoulutus\b|"
    r"\bhögskoleutbildning|\bakademisk\w*|\b\w*examen\b|\butbildning inom\b|"
    r"\b(?:videregående )?uddannelse\b|\b(?:abgeschlossenes )?studium\b|\b\w*abschluss\b",
    re.IGNORECASE,
)
_EXPERIENCE_COUNTS = re.compile(
    r"\bequivalent\b|\bor (?:similar|comparable|relevant|corresponding)\b|\balternative\b|"
    r"\bor (?:\w+ ){0,4}(?:experience|expertise|portfolio)\b|\bvastaav\w+|"
    r"\bmotsvarande\b|\btilsvarende\b|\bvergleichbar\w*|\bgleichwertig\w*",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class DegreeNeed:
    level: Degree
    required: bool
    # "Or equivalent experience": the degree isn't the only way in.
    or_experience: bool
    text: str


def read_degree(must: Iterable[str], nice: Iterable[str]) -> DegreeNeed | None:
    """The degree in an ad's requirement lines. Of "BSc or MSc", the lower one is enough."""
    for lines, required in ((must, True), (nice, False)):
        for text in lines:
            found = degrees_in(text)
            if found:
                return DegreeNeed(found[0], required, bool(_EXPERIENCE_COUNTS.search(text)), text)
    return None


def degrees_in(text: str) -> list[Degree]:
    """The degrees a text names, lowest first. "any" when it only says there should be one."""
    found: list[Degree] = [level for level, pattern in _LEVELS if pattern.search(text)]
    if not found and _SOME_DEGREE.search(text):
        found.append("any")
    return found
