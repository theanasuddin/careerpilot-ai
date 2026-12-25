"""Finding jobs for one person, with their own scores and verdicts next to each.

The Jobs page and the agent both search through here, so a filter means the same in both.
"""

import uuid
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any, Literal, NamedTuple

from sqlalchemy import (
    ColumnElement,
    Select,
    and_,
    cast,
    false,
    func,
    literal,
    not_,
    or_,
    select,
    true,
)
from sqlalchemy.dialects.postgresql import ARRAY, REGCONFIG
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import InstrumentedAttribute
from sqlalchemy.types import Text

from landswell.db.models import (
    Application,
    Company,
    Job,
    JobFeedback,
    JobRequirements,
    Match,
)
from landswell.jobs.visible import visible_to
from landswell.matching.person import skills_of
from landswell.matching.related import names_for
from landswell.matching.score import POSSIBLE, STRONG, Fit
from landswell.matching.service import Matcher, ad_of, refresh_matches
from landswell.matching.words import Strength
from landswell.profile import store
from landswell.reading.roles import KINDS
from landswell.reading.skills import skill_named

WorkMode = Literal["onsite", "hybrid", "remote"]
EmploymentType = Literal["full_time", "part_time", "contract", "internship", "thesis"]
Verdict = Literal["good", "bad"]
KindChoice = Literal[
    "software",
    "data",
    "cloud",
    "security",
    "testing",
    "hardware",
    "solutions",
    "leading",
    "design",
    "business",
]
# What someone can ask about Finnish, each covering one or two of the reader's verdicts.
FinnishChoice = Literal["not_asked", "plus", "needed"]
FINNISH_VERDICTS: dict[FinnishChoice, tuple[str, ...]] = {
    "not_asked": ("not_mentioned", "not_required"),
    "plus": ("plus",),
    "needed": ("required", "likely"),
}
FITS: dict[Strength, ColumnElement[bool]] = {
    "strong": Match.score >= STRONG,
    "possible": Match.score.between(POSSIBLE, STRONG - 1),
    "weak": Match.score < POSSIBLE,
}
NOT_TURNED_DOWN = JobFeedback.verdict.is_distinct_from("bad")
# Some employers leave an ad up after the last day to apply.
TAKES_APPLICATIONS = or_(
    JobRequirements.closes_on.is_(None), JobRequirements.closes_on >= func.current_date()
)
# Saving a job is only a first step. From there on it's an application.
NOT_APPLIED_TO = or_(Application.id.is_(None), Application.stage == "saved")


class JobRow(NamedTuple):
    job: Job
    company: Company | None
    found: JobRequirements | None
    match: Match | None
    feedback: JobFeedback | None
    application: Application | None


@dataclass(frozen=True)
class Viewer:
    """Whoever is looking, and what we compare jobs with."""

    user_id: uuid.UUID
    skills: frozenset[str]
    levels: Mapping[str, Any]
    # None while the profile has nothing to compare.
    matcher: Matcher | None

    def fit(self, row: JobRow) -> Fit | None:
        if self.matcher is None or row.found is None:
            return None
        similarity = row.match.similarity if row.match else None
        return self.matcher.fit(ad_of(row.job, row.found), similarity)


async def read_viewer(session: AsyncSession, user_id: uuid.UUID) -> Viewer:
    """Brings the person's scores up to date first. Commits."""
    matcher = await refresh_matches(session, user_id)
    await session.commit()
    if matcher:
        return Viewer(user_id, matcher.person.skills, matcher.person.languages, matcher)
    parts = await store.read_parts(session, user_id)
    levels = {language.code: language.level for language in parts.languages}
    return Viewer(user_id, skills_of(parts), levels, None)


def with_details[*Ts](statement: Select[*Ts], user_id: uuid.UUID) -> Select[*Ts]:
    """Jobs that people added have no company row, and an ad found a minute ago hasn't been read
    yet."""
    return (
        statement.outerjoin(Company, Company.id == Job.company_id)
        .outerjoin(JobRequirements, JobRequirements.job_id == Job.id)
        .outerjoin(Match, and_(Match.job_id == Job.id, Match.user_id == user_id))
        .outerjoin(JobFeedback, and_(JobFeedback.job_id == Job.id, JobFeedback.user_id == user_id))
        .outerjoin(Application, and_(Application.job_id == Job.id, Application.user_id == user_id))
    )


def select_jobs(user_id: uuid.UUID) -> Select[*tuple[Any, ...]]:
    """Rows with everything a JobRow holds, in its order."""
    statement: Select[*tuple[Any, ...]] = select(
        Job, Company, JobRequirements, Match, JobFeedback, Application
    )
    return with_details(statement, user_id).where(visible_to(user_id))


@dataclass(frozen=True)
class JobFilters:
    q: str | None = None
    countries: list[str] = field(default_factory=list)
    work_modes: list[WorkMode] = field(default_factory=list)
    employment_types: list[EmploymentType] = field(default_factory=list)
    companies: list[str] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)
    languages: list[str] = field(default_factory=list)
    finnish: list[FinnishChoice] = field(default_factory=list)
    kinds: list[KindChoice] = field(default_factory=list)
    fits: list[Strength] = field(default_factory=list)
    feedback: list[Verdict] = field(default_factory=list)
    # Names, as someone would write them. A job has to ask for all of them as a must.
    skills: list[str] = field(default_factory=list)
    posted_within: int | None = None
    # Only what the job boards brought since then.
    new_since: datetime | None = None

    def conditions(self) -> list[ColumnElement[bool]]:
        """Everything but the person's places, for a query made with `with_details`."""
        found: list[ColumnElement[bool]] = [Job.closed_at.is_(None)]
        if self.q:
            query = search_query(self.q)
            found.append(or_(func.numnode(query) == 0, Job.search_vector.op("@@")(query)))
        if self.countries:
            codes = cast([code.upper() for code in self.countries], ARRAY(Text))
            # Remote jobs open to all of Europe (or anywhere) belong in every country's list.
            found.append(
                or_(
                    Job.countries.op("&&")(codes),
                    and_(
                        Job.work_mode == "remote",
                        Job.location_scope.in_(("europe", "global")),
                        func.cardinality(Job.countries) == 0,
                    ),
                )
            )
        if self.work_modes:
            found.append(Job.work_mode.in_(self.work_modes))
        if self.employment_types:
            found.append(Job.employment_type.in_(self.employment_types))
        if self.companies:
            found.append(Company.slug.in_(self.companies))
        elif self.skipped:
            # Someone who picks an employer, or adds a job there, does want to see it.
            found.append(or_(Job.added_by.is_not(None), not_(at_companies(self.skipped))))
        if self.languages:
            found.append(Job.language.in_(self.languages))
        if self.finnish:
            verdicts = [verdict for choice in self.finnish for verdict in FINNISH_VERDICTS[choice]]
            found.append(JobRequirements.finnish.in_(verdicts))
        if self.skills:
            found.append(asks_for(self.skills))
        if self.kinds:
            found.append(of_kinds(role for kind in self.kinds for role in KINDS[kind][1]))
        if self.fits:
            found.append(or_(*(FITS[fit] for fit in self.fits)))
        if self.feedback:
            found.append(JobFeedback.verdict.in_(self.feedback))
        else:
            found.append(NOT_TURNED_DOWN)
        if self.posted_within:
            found.append(Job.listed_at >= datetime.now(UTC) - timedelta(days=self.posted_within))
        if self.new_since:
            found += [Job.first_seen_at > self.new_since, Job.added_by.is_(None)]
        return found


def of_kinds(roles: Iterable[str]) -> ColumnElement[bool]:
    """Jobs of any of these kinds of work, from landswell.reading.roles."""
    return JobRequirements.roles.op("&&")(cast(list(roles), ARRAY(Text)))


def asks_for(names: Iterable[str]) -> ColumnElement[bool]:
    """Jobs that name all of these skills as a must. None do for a word that isn't a skill."""
    known = [skill_named(name) for name in names]
    slugs = [skill.slug for skill in known if skill]
    if len(slugs) < len(known):
        return false()
    return and_(true(), *(names_skill(JobRequirements.must_skills, slug) for slug in slugs))


def names_skill(column: InstrumentedAttribute[list[str]], slug: str) -> ColumnElement[bool]:
    """Ads that name it, or something that only comes with it: "EKS" for Kubernetes."""
    return column.op("&&")(cast(list(names_for(slug)), ARRAY(Text)))


def at_companies(names: Iterable[str]) -> ColumnElement[bool]:
    """Jobs at these employers. "Siili" stands for Siili Solutions too."""
    employer = func.lower(Job.company_name)
    typed = [" ".join(name.lower().split()) for name in names]
    return or_(
        *(or_(employer == name, employer.startswith(f"{name} ", autoescape=True)) for name in typed)
    )


def search_query(q: str) -> ColumnElement[Any]:
    return func.websearch_to_tsquery(cast(literal("english"), REGCONFIG), q)
