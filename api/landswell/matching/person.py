"""What a person brings and what they want, in the terms that ads are read in."""

import itertools
import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from datetime import date

from landswell.db.models import Preferences, Profile, ProfileItem
from landswell.profile.store import ProfileParts
from landswell.reading.degrees import DEGREES, Degree, degrees_in
from landswell.reading.requirements import title_skills
from landswell.reading.roles import closeness, roles_in
from landswell.reading.skills import find_skills, meant_by, with_implied
from landswell.sources.locations import place

DEFAULT_WEIGHTS: dict[str, int] = {
    "skills": 35,
    "experience": 20,
    "role": 15,
    "languages": 15,
    "place": 10,
    "education": 5,
}

# Seniority as a number, so that "a bit above" and "far above" mean something.
LEVELS: dict[str, float] = {"intern": 0, "junior": 1, "mid": 2, "senior": 3, "lead": 4}
TOP_LEVEL = 5.0  # Staff, principal, head, director
# Years of work and the level people usually have by then. Years alone don't make a director.
_LEVEL_BY_YEARS = ((0.0, 1.0), (2.5, 2.0), (5.5, 3.0), (9.0, 4.0))

# Work closer than this to what someone wants counts towards their years.
RELATED_WORK = 0.3
_HALF_TIME = re.compile(
    r"\b(?:part[- ]time|intern(?:ship)?|trainee|osa-?aika\w*|harjoittelija|deltid\w*|praktikant)\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class Places:
    cities: frozenset[str] = frozenset()
    # Countries named on their own, and countries only known from a city in them.
    countries: frozenset[str] = frozenset()
    through_cities: frozenset[str] = frozenset()
    europe: bool = False

    def __bool__(self) -> bool:
        return bool(self.cities or self.countries or self.europe)


@dataclass(frozen=True)
class Person:
    skills: frozenset[str] = frozenset()
    # Kinds of work, from landswell.reading.roles.
    wanted: tuple[str, ...] = ()
    years: float = 0.0
    level: float = 1.0
    # Whether the person said their level, or we worked it out from their years.
    level_given: bool = False
    languages: Mapping[str, str] = field(default_factory=dict)
    degree: Degree | None = None
    places: Places = Places()
    home: Places = Places()
    work_modes: frozenset[str] = frozenset()
    employment_types: frozenset[str] = frozenset()
    weights: Mapping[str, int] = field(default_factory=lambda: DEFAULT_WEIGHTS)
    # Which limits are on, from landswell.matching.score.
    limits: frozenset[str] = frozenset({"role", "language", "level", "skills"})


def describe_person(
    profile: Profile, parts: ProfileParts, preferences: Preferences, today: date | None = None
) -> Person:
    today = today or date.today()
    wanted = wanted_work(profile, parts, preferences)
    years = years_of_work(parts.items, wanted, today)
    given = LEVELS.get(preferences.seniority or "")
    limits = {
        "language": preferences.limit_language,
        "level": preferences.limit_level,
        "role": preferences.limit_role,
        "skills": preferences.limit_skills,
    }
    return Person(
        skills=skills_of(parts),
        wanted=wanted,
        years=years,
        level=given if given is not None else level_after(years),
        level_given=given is not None,
        languages={language.code: language.level for language in parts.languages},
        degree=highest_degree(parts.items, today),
        places=places_of(preferences.locations),
        home=places_of([", ".join(filter(None, [profile.city, profile.country]))]),
        work_modes=frozenset(preferences.work_modes),
        employment_types=frozenset(preferences.employment_types),
        weights=DEFAULT_WEIGHTS | (preferences.weights or {}),
        limits=frozenset(name for name, on in limits.items() if on),
    )


# Few people list these on a CV, but the frameworks they know say it.
BACK_END = {
    "spring-boot", "django", "flask", "fastapi", "nestjs", "express", "nodejs", "dotnet",
    "ruby-on-rails", "laravel", "symfony", "quarkus", "micronaut",
}  # fmt: skip
FRONT_END = {"react", "vue", "angular", "svelte", "nextjs", "nuxt", "remix"}


def skills_of(parts: ProfileParts) -> frozenset[str]:
    """The skills someone listed, those their work and studies mention, and what those bring
    along."""
    found = {slug for skill in parts.skills for slug in meant_by(skill.name)}
    for item in parts.items:
        found.update(title_skills(item.title))
        for text in [item.title, *item.highlights]:
            found.update(match.skill.slug for match in find_skills(text))
    back, front = bool(found & BACK_END), bool(found & FRONT_END)
    if back:
        found.add("back-end-development")
    if front:
        found.update(("front-end-development", "web-development"))
    if back and front:
        found.add("full-stack-development")
    return frozenset(with_implied(found))


def wanted_work(profile: Profile, parts: ProfileParts, preferences: Preferences) -> tuple[str, ...]:
    """The kinds of work someone looks for. Without job titles in their preferences, the
    headline of their profile says it, or else their latest jobs do."""
    jobs = [item.title for item in parts.items if item.kind == "experience"]
    headline = re.split(r"[|/,;\u00b7]", profile.headline or "")
    for titles in (preferences.job_titles, headline, jobs[:2]):
        if found := tuple(dict.fromkeys(role for title in titles for role in roles_in(title))):
            return found
    return ()


def years_of_work(items: Iterable[ProfileItem], wanted: tuple[str, ...], today: date) -> float:
    """Years in work related to what someone wants. Two jobs at once count once."""
    months: dict[int, float] = {}
    for item in items:
        if item.kind != "experience":
            continue
        close = closeness(wanted, roles_in(item.title))
        # Titles our rules don't know count for half: they may be related or not.
        worth = 0.5 if close is None else float(close >= RELATED_WORK)
        if _HALF_TIME.search(item.title):
            worth /= 2
        for month in range(*months_of(item, today)):
            months[month] = max(worth, months.get(month, 0))
    return round(sum(months.values()) / 12, 1)


def months_of(item: ProfileItem, today: date) -> tuple[int, int]:
    """The first month of a job and the month after its last, counted from year 0."""
    now = today.year * 12 + today.month
    start = _month(item.start_date)
    if start is None:
        return 0, 0
    if item.end_date is None:
        # Without an end date it's still going on, or the CV left it out.
        end = now if item.is_current else start + 6
    elif len(item.end_date) == 4:
        # Only the year: halfway through it, as with the start.
        end = max(_month(item.end_date) or 0, start + 6)
    else:
        end = (_month(item.end_date) or 0) + 1
    return start, min(end, now)


def _month(value: str | None) -> int | None:
    if not value:
        return None
    year, _, month = value.partition("-")
    return int(year) * 12 + (int(month) if month else 7)


def level_after(years: float) -> float:
    for (low, level), (high, next_level) in itertools.pairwise(_LEVEL_BY_YEARS):
        if years < high:
            return level + (years - low) / (high - low) * (next_level - level)
    return _LEVEL_BY_YEARS[-1][1]


def highest_degree(items: Iterable[ProfileItem], today: date) -> Degree | None:
    """The best degree someone has or will have within a year."""
    found: list[Degree] = []
    for item in items:
        if item.kind == "education" and _nearly_done(item, today):
            found.extend(degrees_in(item.title)[-1:] or ["any"])
    return max(found, key=DEGREES.index, default=None)


def _nearly_done(item: ProfileItem, today: date) -> bool:
    now = today.year * 12 + today.month
    if item.end_date:
        return (_month(item.end_date) or 0) <= now + 12
    if item.is_current:
        return (_month(item.start_date) or now) <= now - 18
    return True


def places_of(texts: Iterable[str]) -> Places:
    """What a list of cities and countries stands for."""
    cities: set[str] = set()
    countries: set[str] = set()
    through_cities: set[str] = set()
    europe = False
    for text in texts:
        found = place([text])
        cities.update(found.cities)
        (through_cities if found.cities else countries).update(found.countries)
        europe = europe or bool(found.regions & {"europe", "global"})
    return Places(
        cities=frozenset(cities),
        countries=frozenset(countries),
        through_cities=frozenset(through_cities - countries),
        europe=europe,
    )
