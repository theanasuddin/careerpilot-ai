"""Jobs as people see them, next to their own profile."""

import uuid
from collections.abc import Iterable
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from landswell.api.schemas import (
    ApplicationRefOut,
    BreakdownOut,
    CompanyRef,
    ContactOut,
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
from landswell.core.errors import ApiError
from landswell.db.models import Job, JobRequirements
from landswell.demo import DEMO_PERSON
from landswell.jobs.search import JobRow, Viewer, read_viewer, select_jobs
from landswell.matching import explain
from landswell.matching.evidence import Evidence
from landswell.matching.related import comes_from, is_known, once_each
from landswell.matching.score import Ad, Fit
from landswell.matching.service import Matcher, ad_of
from landswell.matching.words import (
    explain_limit,
    explain_part,
    limit_label,
    points_of,
    strength,
)
from landswell.profile import store
from landswell.reading.language_names import LANGUAGE_NAMES
from landswell.reading.salary import Salary
from landswell.reading.skills import catalog

LANGUAGE_LABELS: dict[str, str] = {**LANGUAGE_NAMES}
CARD_SKILLS = 6


def summary(row: JobRow, viewer: Viewer) -> JobSummaryOut:
    return JobSummaryOut(**_summary(row, viewer, viewer.fit(row)))


def _summary(row: JobRow, viewer: Viewer, fit: Fit | None) -> dict[str, Any]:
    job, company, found, _, feedback, application = row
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
        "closes_on": found.closes_on if found else None,
        "salary": str(Salary(**found.salary)) if found and found.salary else None,
        "mine": job.added_by == viewer.user_id,
        "made_up": job.added_by == DEMO_PERSON,
        "finnish": found.finnish if found else None,
        "seniority": found.seniority if found else None,
        "years": found.years if found else None,
        "skills": _skills(once_each(found.must_skills)[:CARD_SKILLS], viewer) if found else [],
        "match": _match(fit) if fit else None,
        "feedback": feedback.verdict if feedback else None,
        "application": ApplicationRefOut.model_validate(application) if application else None,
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
        JobSkillOut(
            slug=slug,
            name=known[slug].name,
            have=is_known(slug, viewer.skills),
            through=known[other].name if (other := comes_from(slug, viewer.skills)) else None,
        )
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
    fit = viewer.fit(row)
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
        closing_text=found.closing_text if found else None,
        # What the person who added the job says about the pay isn't in the ad.
        salary_text=found.salary["text"]
        if found and found.salary and "salary" not in (job.stated or {})
        else None,
        contacts=[ContactOut.model_validate(each) for each in found.contacts] if found else [],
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
    return BreakdownOut(
        points=fit.points,
        parts=[
            ScorePartOut(
                part=part,
                value=round(fit.values[part], 3),
                points=points,
                weight=most,
                text=explain_part(part, fit, ad, person),
            )
            for part, (points, most) in points_of(person, fit).items()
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
