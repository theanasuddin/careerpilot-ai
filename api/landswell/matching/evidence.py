"""What on someone's profile answers each line of an ad, in their own words."""

import re
from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Literal

from landswell.db.models import ProfileItem
from landswell.matching.person import BACK_END, FRONT_END, Person
from landswell.matching.related import is_known, nearest, without_examples
from landswell.matching.score import SPEAKS_IT, SPEAKS_IT_WELL, language_value, met_by
from landswell.profile.store import ProfileParts
from landswell.reading.blocks import Block, Section
from landswell.reading.degrees import DEGREES, Degree, degrees_in
from landswell.reading.language_names import LANGUAGE_NAMES
from landswell.reading.languages import read_languages
from landswell.reading.requirements import title_skills, years_in
from landswell.reading.skills import catalog, find_skills, meant_by, with_implied

# "partly" also covers a line that asks for two things when someone has one of them.
Met = Literal["yes", "partly", "no"]
MAX_QUOTES = 2
MAX_FACTS = 4
MAX_QUOTE = 180
# The order in which a profile's sections count as evidence.
_BEST_FIRST = ("experience", "project", "education", "publication", "volunteering", "certificate")
_CERTIFICATE = re.compile(r"\bcertifi\w+|\bsertifi\w+|\bcertificering\w*", re.IGNORECASE)
_SENTENCE_END = re.compile(r"(?<=[.!?;])\s+(?=[A-ZÄÖÅ0-9])")
_LANGUAGES: Mapping[str, str] = {**LANGUAGE_NAMES}


@dataclass(frozen=True)
class Fact:
    """One thing an ad asks for, and what the profile says about it."""

    # "Python", "Experience" or "Finnish"
    label: str
    met: Met
    # The person's own words when `quoted`, else ours: "4.5 years of related work".
    text: str
    # Where their words stand: "Data Engineer, Stromwerk".
    where: str | None = None
    quoted: bool = False


@dataclass(frozen=True)
class Answer:
    # None when the line asks for nothing that rules can compare, such as "a team player".
    met: Met | None
    facts: tuple[Fact, ...]


@dataclass(frozen=True)
class _Shown:
    """A line of the profile, and where in it each skill stands."""

    text: str
    where: str | None
    spots: Mapping[str, tuple[int, int]]
    certificate: bool = False


class Evidence:
    """Someone's profile, ready to answer the lines of an ad."""

    def __init__(self, person: Person, parts: ProfileParts) -> None:
        self.person = person
        self.shown = [shown for item in sorted(parts.items, key=_order) for shown in _lines(item)]
        self.studies = [item for item in parts.items if item.kind == "education"]
        self.listed: set[str] = set()
        # Which skill on the list stands for another: Docker, when an ad asks for containers.
        self.behind: dict[str, str] = {}
        for skill in parts.skills:
            meant = meant_by(skill.name)
            self.listed |= meant
            for slug in with_implied(meant):
                self.behind.setdefault(slug, skill.name)

    def answer(self, line: Mapping[str, Any]) -> Answer:
        """`line` is a requirement line as stored: text, skills, any_of and optional."""
        text: str = line["text"]
        asked: Sequence[str] = line["skills"] or line["optional"]
        facts = [*self._years(text), *self._degree(text), *self._languages(text)]
        if asked and _CERTIFICATE.search(text):
            facts += self._certificates(asked)
        else:
            facts += self._skills(asked, any_of=line["any_of"])
        # A plus that's missing doesn't make a line of must-haves half met.
        firm: list[Met] = [fact.met for fact, plus in facts if not plus]
        firm = firm or [fact.met for fact, _ in facts]
        met = firm[0] if len(set(firm)) == 1 else "partly" if firm else None
        return Answer(met, tuple(fact for fact, _ in facts)[:MAX_FACTS])

    # Each of these gives facts, and whether the thing is only a plus.

    def _years(self, text: str) -> Iterator[tuple[Fact, bool]]:
        asked = years_in(text)
        if asked is not None:
            short = asked - self.person.years
            met: Met = "yes" if short <= 0.25 else "partly" if short < 2 else "no"
            yield (
                Fact("Experience", met, f"{years_label(self.person.years)} of related work"),
                False,
            )

    def _degree(self, text: str) -> Iterator[tuple[Fact, bool]]:
        asked = degrees_in(text)
        if not asked:
            return
        best = max(self.studies, key=lambda item: DEGREES.index(_degree_of(item)), default=None)
        if self.person.degree is None or best is None:
            yield Fact("Degree", "no", "none on your profile"), False
            return
        enough = DEGREES.index(self.person.degree) >= DEGREES.index(asked[0])
        met: Met = "yes" if enough else "no"
        yield Fact("Degree", met, best.title, best.organization, quoted=True), False

    def _languages(self, text: str) -> Iterator[tuple[Fact, bool]]:
        for need in read_languages([Section("must", "", 0, [Block("item", text)])], None):
            if need.need == "not_required" or "other" in need.codes:
                continue
            code = max(need.codes, key=lambda code: language_value(self.person.languages.get(code)))
            level = self.person.languages.get(code)
            worth = language_value(level)
            met: Met = (
                "yes" if worth >= SPEAKS_IT_WELL else "partly" if worth >= SPEAKS_IT else "no"
            )
            said = "not on your profile" if level is None else f"your level is {level_name(level)}"
            yield Fact(_LANGUAGES.get(code, code), met, said), need.need == "plus"

    def _certificates(self, asked: Sequence[str]) -> Iterator[tuple[Fact, bool]]:
        found = [
            shown for shown in self.shown if shown.certificate and shown.spots.keys() & {*asked}
        ]
        if not found:
            yield Fact("Certificate", "no", "none of these on your profile"), False
        for shown in found[:MAX_QUOTES]:
            yield Fact("Certificate", "yes", shown.text, shown.where, quoted=True), False

    def _skills(self, asked: Sequence[str], *, any_of: bool) -> Iterator[tuple[Fact, bool]]:
        names = {slug: skill.name for slug, skill in catalog().skills.items()}
        asked = [slug for slug in asked if slug in names]
        if any_of:
            asked = without_examples(asked)
        known = [slug for slug in asked if is_known(slug, self.person.skills)]
        missing = [slug for slug in asked if not is_known(slug, self.person.skills)]
        left = known
        for _ in range(MAX_QUOTES):
            best = max(self.shown, key=lambda line: len(line.spots.keys() & {*left}), default=None)
            covered = [slug for slug in left if best and slug in best.spots]
            if best is None or not covered:
                break
            left = [slug for slug in left if slug not in covered]
            words = _excerpt(best.text, best.spots[covered[0]])
            label = _join([names[slug] for slug in covered])
            yield Fact(label, "yes", words, best.where, quoted=True), False
        by_source: dict[str, list[str]] = {}
        for slug in left:
            by_source.setdefault(self._stands_for(slug), []).append(names[slug])
        for source, found in by_source.items():
            yield Fact(_join(found), "yes", source), False
        if known and any_of and met_by(tuple(asked), self.person.skills)[1] == 1:
            # "Python, Go or similar" asks for no more than this.
            return
        close = [(slug, near[0]) for slug in missing if (near := nearest(slug, self.person.skills))]
        for slug, instead in close[: 1 if any_of else MAX_QUOTES]:
            text = f"not on your profile, but you know {names[instead]}"
            yield Fact(names[slug], "partly", text), False
        if any_of and close:
            return
        related = {slug for slug, _ in close}
        if rest := [names[slug] for slug in missing if slug not in related]:
            label = _join(rest) if len(rest) < 4 else f"{', '.join(rest[:3])} and others"
            yield Fact(label, "no", "not on your profile"), False

    def _stands_for(self, slug: str) -> str:
        """Why a skill counts when no line of the profile shows it."""
        if slug in self.listed:
            return "in your skills"
        if slug in self.behind:
            return f"you know {self.behind[slug]}"
        names = catalog().skills
        if slug not in self.person.skills and (near := nearest(slug, self.person.skills)):
            # S3 comes with AWS.
            return f"you know {names[near[0]].name}"
        frameworks = {
            "back-end-development": BACK_END,
            "front-end-development": FRONT_END,
            "web-development": FRONT_END,
        }.get(slug, BACK_END | FRONT_END)
        found = sorted(names[known].name for known in frameworks & self.person.skills)
        return f"you know {found[0]}" if found else "in your skills"


def _order(item: ProfileItem) -> tuple[int, int]:
    known = _BEST_FIRST.index(item.kind) if item.kind in _BEST_FIRST else len(_BEST_FIRST)
    return known, item.position or 0


def _lines(item: ProfileItem) -> Iterable[_Shown]:
    """The points of a job or project first, then its title."""
    # "Tampere University", without the faculty and the group.
    place = (item.organization or "").split(",")[0].strip() or None
    where = ", ".join(filter(None, [item.title, place]))
    for text in item.highlights:
        if spots := _spots(text):
            yield _Shown(text, where, spots)
    spots = _spots(item.title, title=True)
    for slug in with_implied({*title_skills(item.title)}):
        spots.setdefault(slug, (0, len(item.title)))
    if spots:
        yield _Shown(item.title, place, spots, item.kind == "certificate")


def _spots(text: str, *, title: bool = False) -> dict[str, tuple[int, int]]:
    spots: dict[str, tuple[int, int]] = {}
    found = find_skills(text, title=title)
    for match in found:
        spots.setdefault(match.skill.slug, (match.start, match.end))
    for match in found:
        for slug in with_implied({match.skill.slug}):
            spots.setdefault(slug, (match.start, match.end))
    return spots


def _excerpt(text: str, spot: tuple[int, int]) -> str:
    """The sentence a skill stands in, cut down when it's long."""
    start, end = 0, len(text)
    if end > MAX_QUOTE:
        for mark in _SENTENCE_END.finditer(text):
            if mark.end() <= spot[0]:
                start = mark.end()
            elif mark.start() >= spot[1]:
                end = mark.start()
                break
    if end - start <= MAX_QUOTE:
        return text[start:end].strip()
    left = max(start, min((spot[0] + spot[1] - MAX_QUOTE) // 2, end - MAX_QUOTE))
    right = left + MAX_QUOTE
    if left > start:
        left = text.find(" ", left) + 1
    if right < end:
        # Rather at a comma near the end than in the middle of a phrase.
        pause = max(text.rfind(mark, left, right) for mark in (", ", "; ", ": "))
        space = text.rfind(" ", left, right)
        right = max(pause if pause > right - 45 else space, spot[1])
    cut = text[left:right].strip(" ,;:")
    return f"{'\u2026' if left > start else ''}{cut}{'\u2026' if right < end else ''}"


def _degree_of(item: ProfileItem) -> Degree:
    return (degrees_in(item.title)[-1:] or ["any"])[0]


def _join(names: Sequence[str]) -> str:
    if len(names) < 2:
        return "".join(names)
    return f"{', '.join(names[:-1])} and {names[-1]}"


def years_label(years: float) -> str:
    """To the nearest half year. The scorer forgives a missing quarter too."""
    if years < 1:
        return "less than a year"
    halves = f"{round(years * 2) / 2:g}"
    return "a year" if halves == "1" else f"{halves} years"


def level_name(level: str) -> str:
    return "native" if level == "native" else level.upper()
