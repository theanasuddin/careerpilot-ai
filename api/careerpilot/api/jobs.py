"""Browsing, importing and pasting jobs.

Jobs and employers are shared by everyone who signs in, except ads people paste in: those
are only theirs.
"""

import uuid
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Query
from sqlalchemy import (
    ColumnElement,
    Select,
    and_,
    case,
    cast,
    func,
    literal,
    not_,
    or_,
    select,
)
from sqlalchemy.dialects.postgresql import ARRAY, REGCONFIG
from sqlalchemy.types import Text

from careerpilot.api.schemas import (
    ERROR_RESPONSES,
    CompanyOut,
    CompanyRef,
    EmploymentType,
    EnglishVersionOut,
    ErrorOut,
    FacetOut,
    JobFiltersOut,
    JobImportIn,
    JobListOut,
    JobOut,
    JobPasteIn,
    JobSkillOut,
    JobSummaryOut,
    LanguageNeedOut,
    RequirementLineOut,
    RequirementsOut,
    WorkMode,
)
from careerpilot.core.auth import CurrentUserDep
from careerpilot.core.db import SessionDep
from careerpilot.core.errors import ApiError
from careerpilot.db import repositories
from careerpilot.db.models import Company, Job, JobRequirements, Preferences
from careerpilot.db.usage import DAILY_LIMITS, use_one
from careerpilot.jobs.pasted import NotAnAd, add_pasted_ad
from careerpilot.jobs.reading import read_ads
from careerpilot.jobs.refresh import LinkImportError, import_job_link
from careerpilot.profile import store
from careerpilot.reading.language_names import LANGUAGE_NAMES
from careerpilot.reading.skills import catalog, with_implied
from careerpilot.sources.base import make_client
from careerpilot.sources.locations import country_name

router = APIRouter(tags=["jobs"], responses=ERROR_RESPONSES)

WORK_MODE_LABELS = {"onsite": "On-site", "hybrid": "Hybrid", "remote": "Remote"}
EMPLOYMENT_LABELS = {
    "full_time": "Full-time",
    "part_time": "Part-time",
    "contract": "Contract",
    "internship": "Internship",
    "thesis": "Thesis",
}
LANGUAGE_LABELS: dict[str, str] = {**LANGUAGE_NAMES}
# The Finnish filter's choices, each covering one or two of the reader's verdicts.
FinnishChoice = Literal["not_asked", "plus", "needed"]
FINNISH_LABELS = {"not_asked": "Not asked for", "plus": "A plus", "needed": "Needed"}
FINNISH_VERDICTS: dict[str, tuple[str, ...]] = {
    "not_asked": ("not_mentioned", "not_required"),
    "plus": ("plus",),
    "needed": ("required", "likely"),
}
CARD_SKILLS = 6


@dataclass(frozen=True)
class Viewer:
    """What we compare jobs with: the skills and languages on the person's profile."""

    skills: frozenset[str]
    levels: dict[str, Any]


async def _viewer(session: SessionDep, user_id: uuid.UUID) -> Viewer:
    parts = await store.read_parts(session, user_id)
    return Viewer(
        skills=frozenset(with_implied({skill.slug for skill in parts.skills})),
        levels={language.code: language.level for language in parts.languages},
    )


def _visible_to(user_id: uuid.UUID) -> ColumnElement[bool]:
    return or_(Job.added_by.is_(None), Job.added_by == user_id)


def _at_companies(names: Iterable[str]) -> ColumnElement[bool]:
    """Jobs at these employers. "Siili" stands for Siili Solutions too."""
    employer = func.lower(Job.company_name)
    typed = [" ".join(name.lower().split()) for name in names]
    return or_(
        *(or_(employer == name, employer.startswith(f"{name} ", autoescape=True)) for name in typed)
    )


def _skills(slugs: Iterable[str], viewer: Viewer) -> list[JobSkillOut]:
    known = catalog().skills
    return [
        JobSkillOut(slug=slug, name=known[slug].name, have=slug in viewer.skills)
        for slug in slugs
        if slug in known
    ]


def _search_query(q: str) -> ColumnElement[Any]:
    return func.websearch_to_tsquery(cast(literal("english"), REGCONFIG), q)


def _summary(
    job: Job, company: Company | None, found: JobRequirements | None, viewer: Viewer
) -> dict[str, Any]:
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
    }


def _filtered[*Ts](
    statement: Select[*Ts],
    *,
    user_id: uuid.UUID,
    q: str | None,
    countries: list[str],
    work_modes: list[str],
    employment_types: list[str],
    companies: list[str],
    skipped: list[str],
    languages: list[str],
    finnish: list[str],
    posted_within: int | None,
) -> Select[*Ts]:
    statement = statement.where(Job.closed_at.is_(None), _visible_to(user_id))
    if q:
        query = _search_query(q)
        statement = statement.where(
            or_(func.numnode(query) == 0, Job.search_vector.op("@@")(query))
        )
    if countries:
        codes = cast([code.upper() for code in countries], ARRAY(Text))
        # Remote jobs open to all of Europe (or anywhere) belong in every country's list.
        statement = statement.where(
            or_(
                Job.countries.op("&&")(codes),
                and_(
                    Job.work_mode == "remote",
                    Job.location_scope.in_(("europe", "global")),
                    func.cardinality(Job.countries) == 0,
                ),
            )
        )
    if work_modes:
        statement = statement.where(Job.work_mode.in_(work_modes))
    if employment_types:
        statement = statement.where(Job.employment_type.in_(employment_types))
    if companies:
        statement = statement.where(Company.slug.in_(companies))
    elif skipped:
        # Someone who picks an employer, or pastes in its ad, does want to see it.
        statement = statement.where(or_(Job.added_by.is_not(None), not_(_at_companies(skipped))))
    if languages:
        statement = statement.where(Job.language.in_(languages))
    if finnish:
        verdicts = [verdict for choice in finnish for verdict in FINNISH_VERDICTS[choice]]
        statement = statement.where(JobRequirements.finnish.in_(verdicts))
    if posted_within:
        statement = statement.where(
            Job.listed_at >= datetime.now(UTC) - timedelta(days=posted_within)
        )
    return statement


def _with_details() -> Select[Job, Company | None, JobRequirements | None]:
    # Pasted ads have no company row, and an ad found a minute ago hasn't been read yet.
    statement: Select[Any, Any, Any] = select(Job, Company, JobRequirements)
    return statement.outerjoin(Company, Company.id == Job.company_id).outerjoin(
        JobRequirements, JobRequirements.job_id == Job.id
    )


@router.get("/jobs")
async def list_jobs(
    user: CurrentUserDep,
    session: SessionDep,
    q: Annotated[str | None, Query(max_length=200)] = None,
    country: Annotated[list[str], Query(max_length=30)] = [],  # noqa: B006
    work_mode: Annotated[list[WorkMode], Query()] = [],  # noqa: B006
    employment_type: Annotated[list[EmploymentType], Query()] = [],  # noqa: B006
    company: Annotated[list[str], Query(max_length=60)] = [],  # noqa: B006
    language: Annotated[list[str], Query(max_length=10)] = [],  # noqa: B006
    finnish: Annotated[list[FinnishChoice], Query()] = [],  # noqa: B006
    posted_within: Annotated[int | None, Query(ge=1, le=90)] = None,
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
    offset: Annotated[int, Query(ge=0, le=5000)] = 0,
) -> JobListOut:
    """Open jobs, newest first, or best match first when searching."""
    q = (q or "").strip() or None
    skipped = await session.scalar(
        select(Preferences.excluded_companies).where(Preferences.user_id == user.id)
    )
    filters: dict[str, Any] = {
        "user_id": user.id,
        "q": q,
        "countries": country,
        "work_modes": list(work_mode),
        "employment_types": list(employment_type),
        "companies": company,
        "skipped": skipped or [],
        "languages": language,
        "finnish": list(finnish),
        "posted_within": posted_within,
    }
    total = await session.scalar(
        _filtered(
            select(func.count())
            .select_from(Job)
            .outerjoin(Company, Company.id == Job.company_id)
            .outerjoin(JobRequirements, JobRequirements.job_id == Job.id),
            **filters,
        )
    )
    statement = _filtered(_with_details(), **filters)
    if q:
        rank = func.ts_rank_cd(Job.search_vector, _search_query(q))
        statement = statement.order_by(rank.desc(), Job.listed_at.desc(), Job.id.desc())
    else:
        statement = statement.order_by(Job.listed_at.desc(), Job.id.desc())
    rows = await session.execute(statement.limit(limit).offset(offset))
    viewer = await _viewer(session, user.id)
    return JobListOut(
        items=[
            JobSummaryOut(**_summary(job, company, found, viewer)) for job, company, found in rows
        ],
        total=total or 0,
        limit=limit,
        offset=offset,
    )


@router.get("/jobs/filters")
async def job_filters(user: CurrentUserDep, session: SessionDep) -> JobFiltersOut:
    """What the filters can offer, with how many open jobs each choice has."""
    open_jobs = and_(Job.closed_at.is_(None), _visible_to(user.id))
    country = func.unnest(Job.countries).label("value")
    country_rows = await session.execute(
        select(country, func.count())
        .where(open_jobs)
        .group_by(country)
        .order_by(func.count().desc())
    )
    company_rows = await session.execute(
        select(Company.slug, Company.name, func.count(Job.id))
        .join(Job, Job.company_id == Company.id)
        .where(open_jobs)
        .group_by(Company.id)
        .order_by(Company.name)
    )

    async def facet(
        column: Any, labels: dict[str, str], *, keep_unknown: bool = False
    ) -> list[FacetOut]:
        rows = await session.execute(
            select(column, func.count())
            .where(open_jobs, column.is_not(None))
            .group_by(column)
            .order_by(func.count().desc())
        )
        return [
            FacetOut(value=value, label=labels.get(value) or str(value).upper(), count=count)
            for value, count in rows
            if keep_unknown or value in labels
        ]

    choice = case(
        *(
            (JobRequirements.finnish.in_(verdicts), value)
            for value, verdicts in FINNISH_VERDICTS.items()
        )
    )
    finnish = {
        value: count
        for value, count in await session.execute(
            select(choice, func.count())
            .join(Job, Job.id == JobRequirements.job_id)
            .where(open_jobs)
            .group_by(choice)
        )
    }
    stats = (
        await session.execute(
            select(
                select(func.count()).select_from(Job).where(open_jobs).scalar_subquery(),
                select(func.count()).select_from(Company).scalar_subquery(),
                select(func.max(Company.last_success_at)).scalar_subquery(),
            )
        )
    ).one()
    return JobFiltersOut(
        countries=[
            FacetOut(value=code, label=country_name(code), count=count)
            for code, count in country_rows
        ],
        companies=[
            FacetOut(value=slug, label=name, count=count) for slug, name, count in company_rows
        ],
        work_modes=await facet(Job.work_mode, WORK_MODE_LABELS),
        employment_types=await facet(Job.employment_type, EMPLOYMENT_LABELS),
        # A language we have no name for still gets a choice, under its code.
        languages=await facet(Job.language, LANGUAGE_LABELS, keep_unknown=True),
        finnish=[
            FacetOut(value=value, label=label, count=finnish.get(value, 0))
            for value, label in FINNISH_LABELS.items()
        ],
        open_jobs=stats[0] or 0,
        company_count=stats[1] or 0,
        last_refreshed_at=stats[2],
    )


def _requirements(found: JobRequirements, viewer: Viewer) -> RequirementsOut:
    english: dict[str, str] = (found.english or {}).get("lines", {})

    def lines(stored: list[dict[str, Any]]) -> list[RequirementLineOut]:
        return [
            RequirementLineOut(
                text=line["text"],
                english=english.get(line["text"]),
                skills=_skills([*line["skills"], *line["optional"]], viewer),
                any_of=line["any_of"],
            )
            for line in stored
        ]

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


async def _job_out(session: SessionDep, job_id: int, user_id: uuid.UUID) -> JobOut:
    row = (
        await session.execute(_with_details().where(Job.id == job_id, _visible_to(user_id)))
    ).one_or_none()
    if row is None:
        raise ApiError(404, "not_found", "We couldn't find that job.")
    job, company, found = row
    viewer = await _viewer(session, user_id)
    english = None
    if found and found.english:
        english = EnglishVersionOut(
            title=found.english["title"],
            summary=found.english["summary"],
            made_by=found.english_by or "a model",
        )
    return JobOut(
        **_summary(job, company, found, viewer),
        department=job.department,
        description_html=job.description_html,
        url=job.url or None,
        apply_url=job.apply_url,
        published_at=job.published_at,
        first_seen_at=job.first_seen_at,
        last_seen_at=job.last_seen_at,
        requirements=_requirements(found, viewer) if found else None,
        english=english,
        compared=bool(viewer.skills),
    )


async def _count_addition(session: SessionDep, user_id: uuid.UUID) -> None:
    if not await use_one(session, user_id, "add_job"):
        raise ApiError(
            429,
            "daily_limit",
            f"You've added {DAILY_LIMITS['add_job']} jobs today. Try again tomorrow.",
        )


@router.get("/jobs/{job_id}", responses={404: {"model": ErrorOut, "description": "No such job"}})
async def read_job(job_id: int, user: CurrentUserDep, session: SessionDep) -> JobOut:
    return await _job_out(session, job_id, user.id)


_TOO_MANY: dict[int | str, dict[str, Any]] = {
    429: {"model": ErrorOut, "description": "Today's additions are used up"}
}


@router.post(
    "/jobs/import",
    responses={
        404: {"model": ErrorOut, "description": "The job is no longer on its board"},
        502: {"model": ErrorOut, "description": "The job board couldn't be read"},
        **_TOO_MANY,
    },
)
async def import_job(body: JobImportIn, user: CurrentUserDep, session: SessionDep) -> JobOut:
    """Add a job from its link on a supported board, along with the rest of that board."""
    await repositories.get_or_create_profile(session, user.id, user.email)
    await _count_addition(session, user.id)
    await session.commit()
    try:
        async with make_client() as client:
            job_id = await import_job_link(session, client, body.url)
    except LinkImportError as exc:
        code = {404: "job_gone", 422: "unsupported_link", 502: "board_unavailable"}.get(
            exc.status, "import_failed"
        )
        raise ApiError(exc.status, code, str(exc)) from exc
    await read_ads(session, job_ids=[job_id])
    await session.commit()
    return await _job_out(session, job_id, user.id)


@router.post("/jobs/paste", responses=_TOO_MANY)
async def paste_job(body: JobPasteIn, user: CurrentUserDep, session: SessionDep) -> JobOut:
    """Add a job from the text of its ad. Only the person who adds it sees it."""
    await repositories.get_or_create_profile(session, user.id, user.email)
    await _count_addition(session, user.id)
    try:
        job_id = await add_pasted_ad(
            session,
            user.id,
            title=body.title,
            company=body.company,
            text=body.text,
            pasted_html=body.html,
            location=body.location,
            url=body.url,
        )
    except NotAnAd as exc:
        raise ApiError(422, "not_an_ad", str(exc), field="text") from exc
    await session.commit()
    return await _job_out(session, job_id, user.id)


@router.delete(
    "/jobs/{job_id}",
    status_code=204,
    responses={404: {"model": ErrorOut, "description": "No such job"}},
)
async def delete_job(job_id: int, user: CurrentUserDep, session: SessionDep) -> None:
    """Delete an ad this person pasted in. Jobs from boards can't be deleted."""
    job = await session.scalar(select(Job).where(Job.id == job_id, Job.added_by == user.id))
    if job is None:
        raise ApiError(404, "not_found", "We couldn't find that job among the ads you pasted.")
    await session.delete(job)
    await session.commit()


@router.get("/companies")
async def list_companies(user: CurrentUserDep, session: SessionDep) -> list[CompanyOut]:
    """Every employer whose board we read, and how the last read went."""
    rows = await session.scalars(select(Company).order_by(Company.name))
    return [CompanyOut.model_validate(company) for company in rows]
