"""What the open jobs within someone's reach ask for, and what would bring more of them.

Within reach are the jobs in their places and their line of work, at their level and in
languages they speak. A skill they lack doesn't put a job out of reach, because those skills are
what this is about. Everything is counted by the rules that make the scores, so the numbers
agree with the rest of the app. The agent's question about skills to learn is answered here too.
"""

from collections import Counter
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from typing import Any

from sqlalchemy import ColumnElement, func, not_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from landswell.db.models import Company, Job, JobRequirements, Match, Preferences
from landswell.jobs.search import (
    FINNISH_VERDICTS,
    NOT_TURNED_DOWN,
    TAKES_APPLICATIONS,
    FinnishChoice,
    Viewer,
    at_companies,
    with_details,
)
from landswell.jobs.visible import listed_for
from landswell.matching.related import comes_from, is_known, unmet, with_wholes
from landswell.matching.score import POSSIBLE, SPEAKS_IT, STRONG, Ad, Fit
from landswell.matching.service import AD_COLUMNS, Matcher, ad_from
from landswell.reading.language_names import LANGUAGE_NAMES
from landswell.reading.skills import LINES_OF_WORK, catalog, with_implied

# Someone who works in a language with ease.
FLUENT = "c1"
# A skill is often asked for when this share of the jobs does. With fewer jobs than this, one or two
# would decide it.
OFTEN, ENOUGH = 0.03, 40


@dataclass(frozen=True)
class Opening:
    """An open job, compared with the person."""

    job_id: int
    ad: Ad
    similarity: float | None
    # The skills it names as a must, without kinds of work such as data engineering.
    skills: frozenset[str]
    finnish: str
    employer: str
    slug: str | None
    fit: Fit

    @property
    def within_reach(self) -> bool:
        return _held_back_by(self.fit) <= {"skills"}


def _held_back_by(fit: Fit) -> set[str]:
    return {limit.name for limit in fit.limits if limit.certain}


async def jobs_within_reach(session: AsyncSession, viewer: Viewer) -> list[int]:
    """Their IDs, wherever the jobs are, for a list that shows what a number counts."""
    openings = await read_openings(session, viewer, in_place=lambda row: True)
    return [opening.job_id for opening in openings if opening.within_reach]


async def read_openings(
    session: AsyncSession,
    viewer: Viewer,
    *conditions: ColumnElement[bool],
    in_place: Callable[[Any], object] = lambda row: row.in_my_places is not False,
) -> list[Opening]:
    """Every open job in the right place that they haven't turned down."""
    matcher = viewer.matcher
    assert matcher is not None
    wanted = [Job.closed_at.is_(None), TAKES_APPLICATIONS, listed_for(viewer.user_id)]
    skipped = await session.scalar(
        select(Preferences.excluded_companies).where(Preferences.user_id == viewer.user_id)
    )
    if skipped:
        wanted.append(or_(Job.added_by.is_not(None), not_(at_companies(skipped))))
    rows = await session.execute(
        with_details(
            select(
                *AD_COLUMNS,
                Job.company_name,
                Company.slug,
                JobRequirements.must_skills,
                JobRequirements.finnish,
                Match.similarity,
                or_(Match.in_my_places, Job.added_by.is_not(None)).label("in_my_places"),
            ),
            viewer.user_id,
        ).where(*wanted, NOT_TURNED_DOWN, JobRequirements.job_id.is_not(None), *conditions)
    )
    known = catalog().skills
    found: list[Opening] = []
    for row in rows:
        if not in_place(row):
            continue
        ad = ad_from(row)
        named = with_wholes(slug for slug in row.must_skills if slug in known)
        skills = frozenset(named) - LINES_OF_WORK
        fit = matcher.fit(ad, row.similarity)
        found.append(
            Opening(
                row.id, ad, row.similarity, skills, row.finnish, row.company_name, row.slug, fit
            )
        )
    return found


# Skills


@dataclass(frozen=True)
class Gap:
    """A skill they lack."""

    skill: str
    # Jobs that ask for it as a must, among those looked at.
    asked_by: int
    # How many more of them would be strong matches with it.
    opens: int


def worth_learning(viewer: Viewer, reach: Sequence[Opening], most: int) -> list[Gap]:
    """The skills they lack that would help most, the best first. One that a single ad asks for
    says more about that job than about what to learn, so it only counts when there's no other."""
    matcher = viewer.matcher
    assert matcher is not None
    ranked = _ranked(reach)
    lacking = {*unmet([slug for slug, _ in ranked], viewer.skills)}
    often = {slug: count for slug, count in ranked if count > 1}
    asked = often if lacking & often.keys() else dict(ranked)
    gaps: list[Gap] = []
    for slug in unmet(asked, viewer.skills)[: most * 2]:
        learned = _knowing(matcher, skills=viewer.skills | with_implied({slug}))
        opens = sum(
            learned.fit(opening.ad, opening.similarity).total >= STRONG
            for opening in reach
            if slug in opening.skills and opening.fit.total < STRONG
        )
        gaps.append(Gap(catalog().skills[slug].name, asked[slug], opens))
    gaps.sort(key=lambda gap: (gap.opens, gap.asked_by), reverse=True)
    return gaps[:most]


async def often_asked(session: AsyncSession, viewer: Viewer) -> list[str]:
    """The skills that jobs within reach often ask for, the most common first. While there are
    too few jobs to tell, it could be any skill."""
    openings = await read_openings(session, viewer) if viewer.matcher else []
    reach = [opening for opening in openings if opening.within_reach]
    if len(reach) < ENOUGH:
        return list(catalog().skills)
    return [slug for slug, asked_by in _ranked(reach) if asked_by >= OFTEN * len(reach)]


def _ranked(reach: Iterable[Opening]) -> list[tuple[str, int]]:
    """How many jobs ask for each skill, the most asked for first."""
    counts = Counter(slug for opening in reach for slug in opening.skills)
    names = catalog().skills
    # The name settles a tie, so that a list looks the same every time.
    return sorted(counts.items(), key=lambda each: (-each[1], names[each[0]].name.lower()))


def _knowing(matcher: Matcher, **more: Any) -> Matcher:
    """As if they knew this too."""
    return replace(matcher, person=replace(matcher.person, **more))


@dataclass(frozen=True)
class Asked:
    """A skill that jobs ask for as a must."""

    skill: str
    asked_by: int
    known: bool
    # The skill of theirs that brings it along, when their profile doesn't name it.
    through: str | None


def most_asked(viewer: Viewer, reach: Iterable[Opening], most: int) -> list[Asked]:
    names = catalog().skills
    return [
        Asked(
            names[slug].name,
            asked_by,
            is_known(slug, viewer.skills),
            names[other].name if (other := comes_from(slug, viewer.skills)) else None,
        )
        for slug, asked_by in _ranked(reach)[:most]
    ]


# Languages


@dataclass(frozen=True)
class LanguageGap:
    """A language they don't speak well enough."""

    code: str
    # How many more jobs would be within reach with it, and how many more strong matches.
    jobs: int
    strong: int


def worth_speaking(viewer: Viewer, openings: Iterable[Opening], most: int) -> list[LanguageGap]:
    """The languages that would open the most jobs, the best first."""
    matcher = viewer.matcher
    assert matcher is not None
    # An ad written in Finnish may need it without saying so, which limits the score too.
    limited = [
        opening
        for opening in openings
        if _held_back_by(opening.fit) <= {"language", "skills"}
        and any(limit.name == "language" for limit in opening.fit.limits)
    ]
    asked = Counter(
        code
        for opening in limited
        for ask in opening.fit.languages.asks
        if ask.need != "plus" and ask.value < SPEAKS_IT
        for code in ask.codes
        if code in LANGUAGE_NAMES
    )
    # Someone who has named no language is taken to speak English, here as in the scores.
    spoken = matcher.person.languages or {"en": FLUENT}
    gaps: list[LanguageGap] = []
    for code, _ in asked.most_common(most * 2):
        fluent = _knowing(matcher, languages={**spoken, code: FLUENT})
        jobs = strong = 0
        for opening in limited:
            fit = fluent.fit(opening.ad, opening.similarity)
            if _held_back_by(fit) <= {"skills"}:
                jobs += not opening.within_reach
                strong += fit.total >= STRONG
        if jobs:
            gaps.append(LanguageGap(code, jobs, strong))
    gaps.sort(key=lambda gap: (gap.jobs, gap.strong), reverse=True)
    return gaps[:most]


def finnish_split(openings: Iterable[Opening]) -> dict[FinnishChoice, int]:
    """How many need Finnish, call it a plus or don't ask, among the jobs that are within reach
    or would be if it weren't for a language."""
    counts = Counter(
        opening.finnish
        for opening in openings
        if _held_back_by(opening.fit) <= {"language", "skills"}
    )
    return {
        choice: sum(counts[verdict] for verdict in verdicts)
        for choice, verdicts in FINNISH_VERDICTS.items()
    }


# Employers


@dataclass(frozen=True)
class Employer:
    name: str
    # Null for one whose ad they added themselves.
    slug: str | None
    strong: int
    possible: int


def best_employers(reach: Iterable[Opening], most: int) -> list[Employer]:
    """Those with the most jobs that fit."""
    strong: Counter[tuple[str, str | None]] = Counter()
    possible: Counter[tuple[str, str | None]] = Counter()
    for opening in reach:
        key = (opening.employer, opening.slug)
        if opening.fit.total >= STRONG:
            strong[key] += 1
        elif opening.fit.total >= POSSIBLE:
            possible[key] += 1
    found = [
        Employer(name, slug, strong[name, slug], possible[name, slug])
        for name, slug in strong.keys() | possible.keys()
    ]
    found.sort(key=lambda each: (-each.strong, -each.possible, each.name.lower()))
    return found[:most]


# All of it, for the Insights page

SKILLS, LEARN, LANGUAGES, EMPLOYERS = 12, 6, 3, 6


@dataclass(frozen=True)
class Market:
    # Every open job, wherever it is and whatever it's about.
    open_jobs: int
    # The jobs within reach, and how well they fit.
    jobs: int
    strong: int
    possible: int
    skills: Sequence[Asked]
    to_learn: Sequence[Gap]
    languages: Sequence[LanguageGap]
    finnish: Mapping[FinnishChoice, int]
    employers: Sequence[Employer]


async def read_market(session: AsyncSession, viewer: Viewer) -> Market | None:
    """None while the profile has nothing to compare."""
    if viewer.matcher is None:
        return None
    only_mine = await session.scalar(
        select(Preferences.only_my_places).where(Preferences.user_id == viewer.user_id)
    )
    openings = await (
        read_openings(session, viewer)
        if only_mine
        else read_openings(session, viewer, in_place=lambda row: True)
    )
    open_jobs = await session.scalar(
        select(func.count())
        .select_from(Job)
        .where(Job.closed_at.is_(None), listed_for(viewer.user_id))
    )
    reach = [opening for opening in openings if opening.within_reach]
    totals = [opening.fit.total for opening in reach]
    return Market(
        open_jobs=open_jobs or 0,
        jobs=len(reach),
        strong=sum(total >= STRONG for total in totals),
        possible=sum(POSSIBLE <= total < STRONG for total in totals),
        skills=most_asked(viewer, reach, SKILLS),
        to_learn=worth_learning(viewer, reach, LEARN),
        languages=worth_speaking(viewer, openings, LANGUAGES),
        finnish=finnish_split(openings),
        employers=best_employers(reach, EMPLOYERS),
    )
