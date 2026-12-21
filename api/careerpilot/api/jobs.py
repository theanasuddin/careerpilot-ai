"""Browsing and importing jobs. Jobs and employers are shared by everyone who signs in."""

from datetime import UTC, datetime, timedelta
from typing import Annotated, Any

from fastapi import APIRouter, Query
from sqlalchemy import ColumnElement, Select, and_, cast, func, literal, or_, select
from sqlalchemy.dialects.postgresql import ARRAY, REGCONFIG
from sqlalchemy.types import Text

from careerpilot.api.schemas import (
    ERROR_RESPONSES,
    CompanyOut,
    CompanyRef,
    EmploymentType,
    ErrorOut,
    FacetOut,
    JobFiltersOut,
    JobImportIn,
    JobListOut,
    JobOut,
    JobSummaryOut,
    WorkMode,
)
from careerpilot.core.auth import CurrentUserDep
from careerpilot.core.db import SessionDep
from careerpilot.core.errors import ApiError
from careerpilot.db.models import Company, Job
from careerpilot.jobs.refresh import LinkImportError, import_job_link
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
LANGUAGE_LABELS = {
    "en": "English",
    "fi": "Finnish",
    "sv": "Swedish",
    "da": "Danish",
    "no": "Norwegian",
    "de": "German",
    "et": "Estonian",
    "fr": "French",
    "nl": "Dutch",
    "es": "Spanish",
    "it": "Italian",
    "pl": "Polish",
    "pt": "Portuguese",
}


def _search_query(q: str) -> ColumnElement[Any]:
    return func.websearch_to_tsquery(cast(literal("english"), REGCONFIG), q)


def _summary(job: Job, company: Company) -> dict[str, Any]:
    return {
        "id": job.id,
        "title": job.title,
        "company": CompanyRef(
            id=company.id, slug=company.slug, name=company.name, website=company.website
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
    }


def _filtered[*Ts](
    statement: Select[*Ts],
    *,
    q: str | None,
    countries: list[str],
    work_modes: list[str],
    employment_types: list[str],
    companies: list[str],
    languages: list[str],
    posted_within: int | None,
) -> Select[*Ts]:
    statement = statement.where(Job.closed_at.is_(None))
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
    if languages:
        statement = statement.where(Job.language.in_(languages))
    if posted_within:
        statement = statement.where(
            Job.listed_at >= datetime.now(UTC) - timedelta(days=posted_within)
        )
    return statement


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
    posted_within: Annotated[int | None, Query(ge=1, le=90)] = None,
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
    offset: Annotated[int, Query(ge=0, le=5000)] = 0,
) -> JobListOut:
    """Open jobs, newest first, or best match first when searching."""
    q = (q or "").strip() or None
    filters: dict[str, Any] = {
        "q": q,
        "countries": country,
        "work_modes": list(work_mode),
        "employment_types": list(employment_type),
        "companies": company,
        "languages": language,
        "posted_within": posted_within,
    }
    base = select(Job, Company).join(Company, Company.id == Job.company_id)
    total = await session.scalar(
        _filtered(
            select(func.count()).select_from(Job).join(Company, Company.id == Job.company_id),
            **filters,
        )
    )
    statement = _filtered(base, **filters)
    if q:
        rank = func.ts_rank_cd(Job.search_vector, _search_query(q))
        statement = statement.order_by(rank.desc(), Job.listed_at.desc(), Job.id.desc())
    else:
        statement = statement.order_by(Job.listed_at.desc(), Job.id.desc())
    rows = await session.execute(statement.limit(limit).offset(offset))
    return JobListOut(
        items=[JobSummaryOut(**_summary(job, company)) for job, company in rows],
        total=total or 0,
        limit=limit,
        offset=offset,
    )


@router.get("/jobs/filters")
async def job_filters(user: CurrentUserDep, session: SessionDep) -> JobFiltersOut:
    """What the filters can offer, with how many open jobs each choice has."""
    open_jobs = Job.closed_at.is_(None)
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
        open_jobs=stats[0] or 0,
        company_count=stats[1] or 0,
        last_refreshed_at=stats[2],
    )


async def _job_out(session: SessionDep, job_id: int) -> JobOut:
    row = (
        await session.execute(
            select(Job, Company).join(Company, Company.id == Job.company_id).where(Job.id == job_id)
        )
    ).one_or_none()
    if row is None:
        raise ApiError(404, "not_found", "We couldn't find that job.")
    job, company = row
    return JobOut(
        **_summary(job, company),
        department=job.department,
        description_html=job.description_html,
        url=job.url,
        apply_url=job.apply_url,
        published_at=job.published_at,
        first_seen_at=job.first_seen_at,
        last_seen_at=job.last_seen_at,
    )


@router.get("/jobs/{job_id}", responses={404: {"model": ErrorOut, "description": "No such job"}})
async def read_job(job_id: int, user: CurrentUserDep, session: SessionDep) -> JobOut:
    return await _job_out(session, job_id)


@router.post(
    "/jobs/import",
    responses={
        404: {"model": ErrorOut, "description": "The job is no longer on its board"},
        502: {"model": ErrorOut, "description": "The job board couldn't be read"},
    },
)
async def import_job(body: JobImportIn, user: CurrentUserDep, session: SessionDep) -> JobOut:
    """Add a job from its link on a supported board, along with the rest of that board."""
    try:
        async with make_client() as client:
            job_id = await import_job_link(session, client, body.url)
    except LinkImportError as exc:
        code = {404: "job_gone", 422: "unsupported_link", 502: "board_unavailable"}.get(
            exc.status, "import_failed"
        )
        raise ApiError(exc.status, code, str(exc)) from exc
    return await _job_out(session, job_id)


@router.get("/companies")
async def list_companies(user: CurrentUserDep, session: SessionDep) -> list[CompanyOut]:
    """Every employer whose board we read, and how the last read went."""
    rows = await session.scalars(select(Company).order_by(Company.name))
    return [CompanyOut.model_validate(company) for company in rows]
