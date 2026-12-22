"""Jobs as people see them, next to their own profile."""

import uuid
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any, NamedTuple

from sqlalchemy import ColumnElement, Select, and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from careerpilot.api.schemas import (
    BreakdownOut,
    CompanyRef,
    EnglishVersionOut,
    ExplanationOut,
    FactOut,
    JobOut,
    JobSkillOut,
    JobSummaryOut,
    LanguageNeedOut,
    LimitOut,
    MatchOut,
    RequirementLineOut,
    RequirementsOut,
    ScorePartOut,
)
from careerpilot.core.errors import ApiError
from careerpilot.db.models import Company, Job, JobFeedback, JobRequirements, Match
from careerpilot.matching import explain
from careerpilot.matching.evidence import Evidence
from careerpilot.matching.person import skills_of
from careerpilot.matching.score import PARTS, Ad, Fit
from careerpilot.matching.service import Matcher, ad_of, refresh_matches
from careerpilot.matching.words import explain_limit, explain_part, limit_label, strength
from careerpilot.profile import store
from careerpilot.reading.language_names import LANGUAGE_NAMES
from careerpilot.reading.skills import catalog

LANGUAGE_LABELS: dict[str, str] = {**LANGUAGE_NAMES}
CARD_SKILLS = 6


class JobRow(NamedTuple):
    job: Job
    company: Company | None
    found: JobRequirements | None
    match: Match | None
    feedback: JobFeedback | None


@dataclass(frozen=True)
class Viewer:
    """Whoever is looking, and what we compare jobs with."""

    user_id: uuid.UUID
    skills: frozenset[str]
    levels: Mapping[str, Any]
    # None while the profile has nothing to compare.
    matcher: Matcher | None


async def read_viewer(session: AsyncSession, user_id: uuid.UUID) -> Viewer:
    """Brings the person's scores up to date first. Commits."""
    matcher = await refresh_matches(session, user_id)
    await session.commit()
    if matcher:
        return Viewer(user_id, matcher.person.skills, matcher.person.languages, matcher)
    parts = await store.read_parts(session, user_id)
    levels = {language.code: language.level for language in parts.languages}
    return Viewer(user_id, skills_of(parts), levels, None)


def visible_to(user_id: uuid.UUID) -> ColumnElement[bool]:
    return or_(Job.added_by.is_(None), Job.added_by == user_id)


def with_details[*Ts](statement: Select[*Ts], user_id: uuid.UUID) -> Select[*Ts]:
    """Pasted ads have no company row, and an ad found a minute ago hasn't been read yet."""
    return (
        statement.outerjoin(Company, Company.id == Job.company_id)
        .outerjoin(JobRequirements, JobRequirements.job_id == Job.id)
        .outerjoin(Match, and_(Match.job_id == Job.id, Match.user_id == user_id))
        .outerjoin(JobFeedback, and_(JobFeedback.job_id == Job.id, JobFeedback.user_id == user_id))
    )


def select_jobs(user_id: uuid.UUID) -> Select[*tuple[Any, ...]]:
    """Rows with everything a JobRow holds, in its order."""
    statement: Select[*tuple[Any, ...]] = select(Job, Company, JobRequirements, Match, JobFeedback)
    return with_details(statement, user_id).where(visible_to(user_id))


def summary(row: JobRow, viewer: Viewer) -> JobSummaryOut:
    return JobSummaryOut(**_summary(row, viewer, _fit(row, viewer)))


def _fit(row: JobRow, viewer: Viewer) -> Fit | None:
    if viewer.matcher is None or row.found is None:
        return None
    similarity = row.match.similarity if row.match else None
    return viewer.matcher.fit(ad_of(row.job, row.found), similarity)


def _summary(row: JobRow, viewer: Viewer, fit: Fit | None) -> dict[str, Any]:
    job, company, found, _, feedback = row
    return {
        "id": job.id,
        "title": job.title,
        "company": CompanyRef(
            id=company.id if company else None,
            slug=company.slug if company else None,
            name=company.name if company else job.company_name,
            website=company.website if company else None,
        ),
        "location_text": job.location_text,
        "countries": job.countries,
        "cities": job.cities,
        "location_scope": job.location_scope,
        "work_mode": job.work_mode,
        "employment_type": job.employment_type,
        "language": job.language,
        "listed_at": job.listed_at,
        "closed_at": job.closed_at,
        "pasted": job.added_by is not None,
        "finnish": found.finnish if found else None,
        "seniority": found.seniority if found else None,
        "years": found.years if found else None,
        "skills": _skills(found.must_skills[:CARD_SKILLS], viewer) if found else [],
        "match": _match(fit) if fit else None,
        "feedback": feedback.verdict if feedback else None,
    }


def _match(fit: Fit) -> MatchOut:
    first = fit.limits[0] if fit.limits else None
    return MatchOut(
        score=fit.total,
        strength=strength(fit.total),
        limited_by=first.name if first else None,
        note=limit_label(first, fit) if first else None,
        in_my_places=fit.place.in_my_places,
    )


def _skills(slugs: Iterable[str], viewer: Viewer) -> list[JobSkillOut]:
    known = catalog().skills
    return [
        JobSkillOut(slug=slug, name=known[slug].name, have=slug in viewer.skills)
        for slug in slugs
        if slug in known
    ]


async def find_job(session: AsyncSession, job_id: int, user_id: uuid.UUID) -> JobRow:
    row = (await session.execute(select_jobs(user_id).where(Job.id == job_id))).one_or_none()
    if row is None:
        raise ApiError(404, "not_found", "We couldn't find that job.")
    return JobRow(*row)


async def job_out(session: AsyncSession, job_id: int, user_id: uuid.UUID) -> JobOut:
    """Everything on the page of a job."""
    viewer = await read_viewer(session, user_id)
    row = await find_job(session, job_id, user_id)
    job, found = row.job, row.found
    fit = _fit(row, viewer)
    evidence: Evidence | None = None
    explanation: ExplanationOut | None = None
    if viewer.matcher and found:
        person = viewer.matcher.person
        parts = await store.read_parts(session, user_id)
        evidence = Evidence(person, parts)
        sources = explain.read_sources(job, found, person, parts)
        if said := await explain.stored(session, user_id, job_id, sources):
            explanation = ExplanationOut.model_validate(said)
    english = None
    if found and found.english:
        english = EnglishVersionOut(
            title=found.english["title"],
            summary=found.english["summary"],
            made_by=found.english_by or "a model",
        )
    return JobOut(
        **_summary(row, viewer, fit),
        department=job.department,
        description_html=job.description_html,
        url=job.url or None,
        apply_url=job.apply_url,
        published_at=job.published_at,
        first_seen_at=job.first_seen_at,
        last_seen_at=job.last_seen_at,
        requirements=_requirements(found, viewer, evidence) if found else None,
        english=english,
        compared=bool(viewer.skills),
        breakdown=_breakdown(fit, ad_of(job, found), viewer.matcher)
        if fit and found and viewer.matcher
        else None,
        explanation=explanation,
        feedback_reasons=row.feedback.reasons if row.feedback else [],  # type: ignore[arg-type]
    )


def _breakdown(fit: Fit, ad: Ad, matcher: Matcher) -> BreakdownOut:
    person = matcher.person
    weights = {part: max(person.weights.get(part, 0), 0) for part in PARTS}
    whole = sum(weights.values()) or 1
    return BreakdownOut(
        points=fit.points,
        parts=[
            ScorePartOut(
                part=part,
                value=round(value, 3),
                weight=round(100 * weights[part] / whole),
                text=explain_part(part, fit, ad, person),
            )
            for part, value in fit.values.items()
        ],
        limits=[
            LimitOut(
                name=limit.name,
                cap=limit.cap,
                certain=limit.certain,
                text=explain_limit(limit, fit),
            )
            for limit in fit.limits
        ],
    )


def _requirements(
    found: JobRequirements, viewer: Viewer, evidence: Evidence | None
) -> RequirementsOut:
    english: dict[str, str] = (found.english or {}).get("lines", {})

    def lines(stored: list[dict[str, Any]]) -> list[RequirementLineOut]:
        result: list[RequirementLineOut] = []
        for line in stored:
            answer = evidence.answer(line) if evidence else None
            result.append(
                RequirementLineOut(
                    text=line["text"],
                    english=english.get(line["text"]),
                    skills=_skills([*line["skills"], *line["optional"]], viewer),
                    any_of=line["any_of"],
                    met=answer.met if answer else None,
                    facts=[FactOut.model_validate(fact) for fact in answer.facts] if answer else [],
                )
            )
        return result

    return RequirementsOut(
        must=lines(found.must),
        nice=lines(found.nice),
        must_skills=_skills(found.must_skills, viewer),
        nice_skills=_skills(found.nice_skills, viewer),
        mentioned_skills=_skills(found.mentioned_skills, viewer),
        languages=[
            LanguageNeedOut(
                names=[LANGUAGE_LABELS.get(code, "Another language") for code in need["codes"]],
                need=need["need"],
                evidence=need["evidence"],
                your_level=next(
                    (viewer.levels[code] for code in need["codes"] if code in viewer.levels), None
                ),
            )
            for need in found.languages
        ],
        conditions=found.conditions,  # type: ignore[arg-type]
    )
