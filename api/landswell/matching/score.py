"""The score: how well a job fits a person, from 0 to 100.

Six parts each say how well they fit, from 0 to 1, and count as much as their weight says.
Then come the limits: a job that needs a language someone doesn't speak stays low, however
well the rest fits, and a job in another line of work never looks like a strong match.
Everything is plain arithmetic, so the same job and the same profile always give the same
score, and every part can say what it's based on.
"""

import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from functools import lru_cache
from typing import Any, Literal

from landswell.matching.person import LEVELS, TOP_LEVEL, Person, Places, level_after
from landswell.matching.related import (
    comes_with,
    is_nearly_known,
    nearest,
    once_each,
    without_examples,
)
from landswell.reading.degrees import DEGREES
from landswell.reading.requirements import title_skills
from landswell.reading.roles import closeness
from landswell.reading.skills import catalog, find_skills

# Raise this when the arithmetic or a table it uses changes, so every score is made again.
SCORER_VERSION = 5

Part = Literal["skills", "experience", "role", "languages", "place", "education"]
PARTS: tuple[Part, ...] = ("skills", "experience", "role", "languages", "place", "education")
LimitName = Literal["role", "language", "level", "skills"]

STRONG = 75
POSSIBLE = 55
# The most a job can get when something stands in its way, and when something may.
CAPS: dict[LimitName, tuple[int, int]] = {
    "role": (35, 65),
    "language": (40, 60),
    "level": (50, 70),
    "skills": (50, 70),
}
# Two jobs under the same limit still differ by this much of what they'd have without it.
_SHOWS_THROUGH = 0.2


@dataclass(frozen=True)
class Ad:
    """What the rules found in an ad, and where the job is."""

    title: str
    language: str | None = None
    roles: Sequence[str] = ()
    seniority: str | None = None
    years: int | None = None
    must: Sequence[Mapping[str, Any]] = ()
    nice: Sequence[Mapping[str, Any]] = ()
    mentioned_skills: Sequence[str] = ()
    languages: Sequence[Mapping[str, Any]] = ()
    degree: Mapping[str, Any] | None = None
    countries: Sequence[str] = ()
    cities: Sequence[str] = ()
    location_scope: str = "unknown"
    work_mode: str | None = None
    employment_type: str | None = None


@dataclass(frozen=True)
class SkillAsk:
    """One thing an ad asks for. "Python, Go or similar" is one ask with two answers."""

    skills: tuple[str, ...]
    must: bool
    weight: float
    credit: float
    # The person's skills that meet it, or a related one worth part of it.
    met_by: tuple[str, ...]


# Whether a part stands in the way of a job, may do so, or doesn't.
Obstacle = Literal["yes", "maybe", "no"]


@dataclass(frozen=True)
class SkillsFit:
    value: float
    asks: tuple[SkillAsk, ...]
    obstacle: Obstacle


@dataclass(frozen=True)
class ExperienceFit:
    value: float
    years_asked: int | None
    years: float
    level_asked: float | None
    level: float
    obstacle: Obstacle


@dataclass(frozen=True)
class RoleFit:
    value: float
    # How close the title's kind of work is, or None when the title doesn't say.
    closeness: float | None
    # How close the ad's meaning is to the profile's, next to other ads.
    meaning: float | None
    obstacle: Obstacle


@dataclass(frozen=True)
class LanguageAsk:
    codes: tuple[str, ...]
    need: str
    # The person's best level in any of these, or None.
    level: str | None
    value: float


@dataclass(frozen=True)
class LanguagesFit:
    value: float
    asks: tuple[LanguageAsk, ...]
    obstacle: Obstacle


PlaceReason = Literal[
    "city", "nearby", "country", "home", "remote", "elsewhere", "unknown", "anywhere"
]


@dataclass(frozen=True)
class PlaceFit:
    value: float
    reason: PlaceReason
    mode_fits: bool
    type_fits: bool

    @property
    def in_my_places(self) -> bool:
        return self.reason != "elsewhere"


@dataclass(frozen=True)
class EducationFit:
    value: float
    asked: Mapping[str, Any] | None
    degree: str | None


@dataclass(frozen=True)
class Limit:
    name: LimitName
    # The most the job can get because of it.
    cap: int
    certain: bool


@dataclass(frozen=True)
class Fit:
    total: int
    # What the parts add up to before the limits.
    points: int
    skills: SkillsFit
    experience: ExperienceFit
    role: RoleFit
    languages: LanguagesFit
    place: PlaceFit
    education: EducationFit
    # What holds the score down, the strictest first.
    limits: tuple[Limit, ...]

    @property
    def values(self) -> dict[Part, float]:
        return {part: getattr(self, part).value for part in PARTS}


def score(person: Person, ad: Ad, meaning: float | None = None) -> Fit:
    """`meaning` is how close the ad's text is to the profile, from 0 to 1, when known."""
    skills = _skills(person, ad)
    experience = _experience(person, ad)
    role = _role(person, ad, meaning)
    languages = _languages(person, ad)
    place = _place(person, ad)
    education = _education(person, ad)
    values = {
        "skills": skills.value,
        "experience": experience.value,
        "role": role.value,
        "languages": languages.value,
        "place": place.value,
        "education": education.value,
    }
    weights = {part: max(person.weights.get(part, 0), 0) for part in PARTS}
    points = (
        100 * sum(weights[part] * values[part] for part in PARTS) / (sum(weights.values()) or 1)
    )
    obstacles: dict[LimitName, Obstacle] = {
        "role": role.obstacle,
        "language": languages.obstacle,
        "level": experience.obstacle,
        "skills": skills.obstacle,
    }
    limits = _limits(obstacles, person.limits)
    caps = [limit.cap - _SHOWS_THROUGH * (100 - points) for limit in limits]
    return Fit(
        total=max(round(min([points, *caps])), 0),
        points=round(points),
        skills=skills,
        experience=experience,
        role=role,
        languages=languages,
        place=place,
        education=education,
        limits=limits,
    )


def _limits(
    obstacles: Mapping[LimitName, Obstacle], switched_on: frozenset[str]
) -> tuple[Limit, ...]:
    found = [
        Limit(name, CAPS[name][0 if obstacle == "yes" else 1], obstacle == "yes")
        for name, obstacle in obstacles.items()
        if obstacle != "no" and name in switched_on
    ]
    return tuple(sorted(found, key=lambda limit: limit.cap))


# Skills

IN_TITLE, MUST, NICE, MENTIONED = 3.0, 2.0, 1.0, 0.5
# Knowing Scrum or Excel says less about a fit than knowing Spark.
_GROUP_WEIGHTS = {"Ways of working": 0.4, "Business tools": 0.6}
# An ad that names one skill says little. With few asks the value stays near this one.
_USUAL_SKILLS = 0.35
_USUAL_WEIGHT = 3.0
# Someone with fewer of the must-haves than this isn't a strong match, or hardly a match.
_HALF_OF_THEM = 0.5
_FEW_OF_THEM = 0.2
_ENOUGH_ASKS = 3


def _skills(person: Person, ad: Ad) -> SkillsFit:
    known = catalog().skills
    wishes: list[tuple[tuple[str, ...], float]] = []
    seen: set[str] = set()

    def add(slugs: Iterable[str], weight: float) -> None:
        new = tuple(slug for slug in slugs if slug not in seen and slug in known)
        if new:
            seen.update(new)
            wishes.append((new, weight))

    def add_line(line: Mapping[str, Any], weight: float) -> None:
        if line["any_of"]:
            add(line["skills"], weight)
        else:
            for slug in line["skills"]:
                add([slug], weight)

    # "Java Developer": what the title names comes first. Names of fields, such as data
    # engineering, count less here, because the kind of work is a part of its own.
    fields = title_skills(ad.title)
    for slug in _named_in(ad.title, ad.language):
        if slug not in fields:
            add([slug], IN_TITLE)
    for slug in fields:
        add([slug], NICE)
    for line in ad.must:
        add_line(line, MUST)
    for line in ad.must:
        for slug in line["optional"]:
            add([slug], NICE)
    for line in ad.nice:
        add_line(line, NICE)
        for slug in line["optional"]:
            add([slug], NICE)
    for slug in ad.mentioned_skills:
        add([slug], MENTIONED)
    asks: list[SkillAsk] = []
    for slugs, weight in _once_each(wishes):
        importance = max(_GROUP_WEIGHTS.get(known[slug].group, 1.0) for slug in slugs)
        answers, credit = met_by(slugs, person.skills)
        asks.append(SkillAsk(slugs, weight >= MUST, weight * importance, credit, answers))
    weight = sum(ask.weight for ask in asks)
    met = sum(ask.weight * ask.credit for ask in asks)
    value = (met + _USUAL_WEIGHT * _USUAL_SKILLS) / (weight + _USUAL_WEIGHT)
    return SkillsFit(value, tuple(asks), _missing_skills(asks))


def _once_each(
    wishes: list[tuple[tuple[str, ...], float]],
) -> Iterable[tuple[tuple[str, ...], float]]:
    """ "AWS (EC2, S3, RDS)" is one wish with its details, and "Jest and Vitest" are close to
    one. It's as firm as the firmest of them."""
    alone = {slugs[0]: weight for slugs, weight in wishes if len(slugs) == 1}
    firm = dict.fromkeys(once_each(alone), 0.0)
    for slug, weight in alone.items():
        near = (one for one in firm if comes_with(slug, {one}) or is_nearly_known(slug, {one}))
        for one in (slug,) if slug in firm else near:
            firm[one] = max(firm[one], weight)
    for slugs, weight in wishes:
        first, *others = slugs
        if others:
            yield without_examples(slugs), weight
        elif first in firm:
            yield slugs, firm[first]


def _missing_skills(asks: list[SkillAsk]) -> Obstacle:
    must = [ask for ask in asks if ask.must]
    if len(must) < _ENOUGH_ASKS:
        return "no"
    share = sum(ask.weight * ask.credit for ask in must) / sum(ask.weight for ask in must)
    return "yes" if share < _FEW_OF_THEM else "maybe" if share < _HALF_OF_THEM else "no"


@lru_cache(maxsize=4096)
def _named_in(title: str, language: str | None) -> tuple[str, ...]:
    return tuple(found.skill.slug for found in find_skills(title, language, title=True))


def met_by(slugs: tuple[str, ...], skills: frozenset[str]) -> tuple[tuple[str, ...], float]:
    """Which of someone's skills answer an ask, and how well, from 0 to 1."""
    known = tuple(slug for slug in slugs if slug in skills)
    if known:
        # One of "Python, Java or Go" is all it takes. Of a list of eight, one is a start.
        enough = 1 if len(slugs) <= 3 else 2 if len(slugs) <= 6 else 3
        return known, max(min(len(known) / enough, 1.0), 0.5)
    close = [found for slug in slugs if (found := nearest(slug, skills))]
    if not close:
        return (), 0.0
    slug, worth = max(close, key=lambda found: found[1])
    return (slug,), worth


# Experience

_UNKNOWN_EXPERIENCE = 0.75
_YEAR_SHORT = 0.22
_LEVEL_SHORT = 0.35
# From here on a job may be out of reach, and from here on it is.
_LEVELS_SHORT = (1.2, 1.8)
_YEARS_SHORT = (2.0, 3.0)
_TOP = re.compile(
    r"\b(?:staff|principal|distinguished|head|director|vp|vice president|chief|c[tieo]o)\b",
    re.IGNORECASE,
)
_MANAGES_PEOPLE = re.compile(r"\bengineering manager\b", re.IGNORECASE)
_MANAGER_LEVEL = 4.5
# "Software Engineer II". The first is a junior, the third a senior.
_GRADE = re.compile(r"\b(?:engineer|developer|scientist|analyst|specialist) (I{1,3}|IV|[1-4])\b")
_GRADES = {"I": 1.0, "II": 2.0, "III": 3.0, "IV": 4.0}


def level_of(ad: Ad) -> float | None:
    if ad.seniority == "lead" and _TOP.search(ad.title):
        return TOP_LEVEL
    if ad.seniority == "lead" and _MANAGES_PEOPLE.search(ad.title):
        return _MANAGER_LEVEL
    if ad.seniority is None and (grade := _GRADE.search(ad.title)):
        return _GRADES.get(grade[1]) or float(grade[1])
    return LEVELS.get(ad.seniority or "")


def _experience(person: Person, ad: Ad) -> ExperienceFit:
    level = level_of(ad)
    values: list[float] = []
    obstacles: list[Obstacle] = ["no"]
    if ad.years is not None:
        short = ad.years - person.years
        values.append(1.0 if short <= 0.25 else max(0.0, 1 - _YEAR_SHORT * short))
        obstacles.append(_beyond(short, _YEARS_SHORT))
    if level is not None:
        gap = level - person.level
        # Half a level up is a normal next step. One down is still a fair job.
        values.append(max(0.0, 1 - _LEVEL_SHORT * max(gap - 0.5, -gap - 1, 0)))
        if level > 0 or ad.employment_type not in person.employment_types:
            obstacles.append(_beyond(abs(gap), _LEVELS_SHORT) if gap > 0 or level == 0 else "no")
    value = 0.6 * min(values) + 0.4 * max(values) if values else _UNKNOWN_EXPERIENCE
    obstacle = max(obstacles, key=("no", "maybe", "yes").index)
    return ExperienceFit(value, ad.years, person.years, level, person.level, obstacle)


def _beyond(gap: float, steps: tuple[float, float]) -> Obstacle:
    return "yes" if gap >= steps[1] else "maybe" if gap >= steps[0] else "no"


# Kind of work

_TITLE_SHARE = 0.6
_ANOTHER_LINE_OF_WORK = 0.25
_RELATED_LINE_OF_WORK = 0.5
_UNKNOWN_WORK = 0.4
# From here down the text of an ad has little in common with a profile.
FAR_APART = 0.2


def _role(person: Person, ad: Ad, meaning: float | None) -> RoleFit:
    close = closeness(person.wanted, ad.roles)
    if close is not None and meaning is not None:
        value = _TITLE_SHARE * close + (1 - _TITLE_SHARE) * meaning
    elif close is not None:
        value = close
    else:
        # The title says nothing, so the text has to.
        value = _UNKNOWN_WORK if meaning is None else meaning
    obstacle: Obstacle = "no"
    if close is None:
        # Without knowing what someone looks for, no job is in the wrong line of work.
        if person.wanted and value < _RELATED_LINE_OF_WORK:
            # "Licensed Therapist" isn't a title we know, but the text of the ad settles it.
            obstacle = "yes" if meaning is not None and meaning <= FAR_APART else "maybe"
    elif close < _RELATED_LINE_OF_WORK:
        obstacle = "yes" if close < _ANOTHER_LINE_OF_WORK else "maybe"
    return RoleFit(value, close, meaning, obstacle)


# Languages

_LEVEL_VALUES = {"native": 1.0, "c2": 1.0, "c1": 1.0, "b2": 0.85, "b1": 0.5, "a2": 0.15, "a1": 0.05}
_IMPLIED_VALUES = {"native": 1.0, "c2": 1.0, "c1": 1.0, "b2": 1.0, "b1": 0.7, "a2": 0.35, "a1": 0.3}
_IMPLIED_UNKNOWN = 0.3
# From here on someone can work in a language, and from here on with ease.
SPEAKS_IT, SPEAKS_IT_WELL = 0.5, 0.85
_MISSED_PLUS = 0.1
# "Another Nordic language": it may be one they speak, or not.
_UNNAMED = "other"


def _languages(person: Person, ad: Ad) -> LanguagesFit:
    value = 1.0
    asks: list[LanguageAsk] = []
    obstacle: Obstacle = "no"
    for need in ad.languages:
        codes = tuple(need["codes"])
        if need["need"] == "not_required":
            continue
        level = _best_level(person.languages, codes)
        if not person.languages:
            # Nothing is known about their languages. Most people here work in English.
            level = "c1" if "en" in codes else None
        if need["need"] == "required":
            worth = 0.6 if _UNNAMED in codes and level is None else language_value(level)
            if worth < SPEAKS_IT:
                obstacle = "yes"
            value = min(value, worth)
        elif need["need"] == "implied":
            worth = _IMPLIED_VALUES.get(level or "", _IMPLIED_UNKNOWN)
            if worth < SPEAKS_IT and obstacle == "no":
                obstacle = "maybe"
            value = min(value, worth)
        else:
            worth = language_value(level)
            if worth < SPEAKS_IT:
                value = max(0.0, value - _MISSED_PLUS)
        asks.append(LanguageAsk(codes, need["need"], level, worth))
    return LanguagesFit(value, tuple(asks), obstacle)


def language_value(level: str | None) -> float:
    return _LEVEL_VALUES.get(level or "", 0)


def _best_level(spoken: Mapping[str, str], codes: tuple[str, ...]) -> str | None:
    return max((spoken[code] for code in codes if code in spoken), key=language_value, default=None)


# Place

# Close enough to live in one and work in the other.
_AREAS: tuple[frozenset[str], ...] = (
    frozenset({"Helsinki", "Espoo", "Vantaa", "Kerava", "Järvenpää", "Hyvinkää"}),
    frozenset({"Stockholm", "Uppsala"}),
    frozenset({"Copenhagen", "Frederiksberg", "Malmö", "Lund"}),
)
_PLACE_VALUES: dict[PlaceReason, float] = {
    "city": 1.0,
    "remote": 1.0,
    "nearby": 0.95,
    "country": 0.9,
    "home": 0.9,
    "anywhere": 0.7,
    "unknown": 0.5,
    "elsewhere": 0.0,
}


def _place(person: Person, ad: Ad) -> PlaceFit:
    reason = place_reason(person, ad)
    mode_fits = not (person.work_modes and ad.work_mode) or ad.work_mode in person.work_modes
    type_fits = (
        not (person.employment_types and ad.employment_type)
        or ad.employment_type in person.employment_types
    )
    value = _PLACE_VALUES[reason] * (1 if mode_fits else 0.5) * (1 if type_fits else 0.4)
    return PlaceFit(value, reason, mode_fits, type_fits)


def place_reason(person: Person, ad: Ad) -> PlaceReason:
    wanted, home = person.places, person.home
    cities, countries = set(ad.cities), set(ad.countries)
    if wanted.cities & cities:
        return "city"
    if nearby_city(wanted.cities, cities):
        return "nearby"
    if wanted.countries & countries:
        return "country"
    if ad.work_mode == "remote" and _open_from(ad, countries, wanted, home):
        return "remote"
    if not countries and ad.location_scope == "unknown":
        return "unknown"
    if wanted.europe and ad.location_scope in ("europe", "global"):
        return "country"
    if not wanted:
        return "home" if (home.countries | home.through_cities) & countries else "anywhere"
    # "Finland" without a city, for someone who named Tampere.
    if not cities and wanted.through_cities & countries:
        return "country"
    return "elsewhere"


def nearby_city(wanted: Iterable[str], cities: Iterable[str]) -> tuple[str, str] | None:
    """A job's city and the one of the person's that it's close to."""
    for area in _AREAS:
        here, theirs = sorted(area & set(cities)), sorted(area & set(wanted))
        if here and theirs:
            return here[0], theirs[0]
    return None


def _open_from(ad: Ad, countries: set[str], wanted: Places, home: Places) -> bool:
    """Whether a remote job can be done from where someone is or wants to be."""
    if not countries:
        return ad.location_scope in ("europe", "global")
    theirs = wanted.countries | wanted.through_cities | home.countries | home.through_cities
    return bool(theirs & countries)


# Education


def _education(person: Person, ad: Ad) -> EducationFit:
    asked = ad.degree
    if asked is None:
        return EducationFit(1.0, None, person.degree)
    rank = DEGREES.index(person.degree) if person.degree else -1
    gap = DEGREES.index(asked["level"]) - rank
    if gap <= 0:
        value = 1.0
    elif not asked["required"]:
        value = 0.7
    else:
        value = 0.4 if gap == 1 else 0.1
        if asked["or_experience"]:
            value = max(value, 0.8 if person.years >= 2 else 0.5)
    return EducationFit(value, asked, person.degree)


__all__ = ["CAPS", "PARTS", "Ad", "Fit", "level_after", "level_of", "score"]
