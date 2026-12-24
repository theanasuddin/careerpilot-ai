"""Browsing, importing and pasting jobs.

Jobs and employers are shared by everyone who signs in, except ads people paste in: those
are only theirs. Scores and feedback belong to one person.
"""

import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Query
from sqlalchemy import ColumnElement, and_, case, func, select

from careerpilot.api.job_views import LANGUAGE_LABELS, job_out, summary
from careerpilot.api.schemas import (
    ERROR_RESPONSES,
    CompanyOut,
    ErrorOut,
    FacetOut,
    JobFiltersOut,
    JobImportIn,
    JobListOut,
    JobListQuery,
    JobOut,
    JobPasteIn,
)
from careerpilot.applications import board
from careerpilot.core.auth import CurrentUserDep, not_in_the_demo
from careerpilot.core.db import SessionDep
from careerpilot.core.errors import ApiError
from careerpilot.db import repositories
from careerpilot.db.models import (
    Company,
    Job,
    JobFeedback,
    JobRequirements,
    Match,
)
from careerpilot.db.usage import DAILY_LIMITS, use_one
from careerpilot.jobs.listing import IN_PLACES, Lists, Places
from careerpilot.jobs.pasted import NotAnAd, add_pasted_ad
from careerpilot.jobs.reading import read_ads
from careerpilot.jobs.refresh import LinkImportError, import_job_link
from careerpilot.jobs.search import (
    FINNISH_VERDICTS,
    FITS,
    FinnishChoice,
    JobRow,
    Verdict,
    of_kinds,
    read_viewer,
    search_query,
    select_jobs,
    with_details,
)
from careerpilot.jobs.visible import listed_for
from careerpilot.matching.words import Strength
from careerpilot.reading.roles import KINDS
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
FINNISH_LABELS: dict[FinnishChoice, str] = {
    "not_asked": "Not asked for",
    "plus": "A plus",
    "needed": "Needed",
}
FIT_LABELS: dict[Strength, str] = {"strong": "Strong", "possible": "Possible", "weak": "Weak"}
FEEDBACK_LABELS: dict[Verdict, str] = {"good": "Good match", "bad": "Not for me"}


@router.get("/jobs")
async def list_jobs(
    user: CurrentUserDep, session: SessionDep, search: Annotated[JobListQuery, Query()]
) -> JobListOut:
    """Open jobs. The best match comes first, or the closest to the words when searching.

    Unless `places` says otherwise, jobs outside the person's places stay out, except when they
    pick a country themselves. Jobs they turned down only come up when `feedback` asks for them.
    `within_reach` leaves the jobs that the Insights page counts.
    """
    viewer = await read_viewer(session, user.id)
    scored = viewer.matcher is not None
    found = await Lists(session, viewer).find(search, new_since=search.new_since)
    everything, mine = (
        await session.execute(
            with_details(select(func.count(), func.count().filter(IN_PLACES)), user.id)
            .select_from(Job)
            .where(*found.everywhere)
        )
    ).one()
    sort, q = search.sort, search.words
    if sort is None or (sort == "fit" and not scored) or (sort == "search" and not q):
        sort = "search" if q else "fit" if scored else "new"
    order: list[ColumnElement[Any]] = [Job.listed_at.desc(), Job.id.desc()]
    if sort == "fit":
        order.insert(0, Match.score.desc().nulls_last())
    elif sort == "search" and q:
        order.insert(0, func.ts_rank_cd(Job.search_vector, search_query(q)).desc())
    rows = await session.execute(
        select_jobs(user.id)
        .where(*found.conditions)
        .order_by(*order)
        .limit(search.limit)
        .offset(search.offset)
    )
    return JobListOut(
        items=[summary(JobRow(*row), viewer) for row in rows],
        total=mine if found.places == "mine" else everything,
        limit=search.limit,
        offset=search.offset,
        sort=sort,
        places=found.places,
        elsewhere=everything - mine if scored else 0,
        scored=scored,
    )


@router.get("/jobs/filters")
async def job_filters(
    user: CurrentUserDep, session: SessionDep, places: Places | None = None
) -> JobFiltersOut:
    """What the filters can offer, with how many open jobs each choice has."""
    viewer = await read_viewer(session, user.id)
    scored = viewer.matcher is not None
    if not scored or places is None:
        _, places = await Lists(session, viewer).usual()
    open_jobs = and_(Job.closed_at.is_(None), listed_for(user.id))
    counted = open_jobs
    if places == "mine":
        counted = and_(open_jobs, IN_PLACES)

    async def count_by(column: Any, *where: ColumnElement[bool]) -> dict[Any, int]:
        rows = await session.execute(
            with_details(select(column, func.count()), user.id)
            .select_from(Job)
            .where(column.is_not(None), *where)
            .group_by(column)
            .order_by(func.count().desc())
        )
        return {value: count for value, count in rows}

    async def facet(
        column: Any, labels: dict[str, str], *, keep_unknown: bool = False
    ) -> list[FacetOut]:
        return [
            FacetOut(value=value, label=labels.get(value) or str(value).upper(), count=count)
            for value, count in (await count_by(column, counted)).items()
            if keep_unknown or value in labels
        ]

    def in_order(labels: dict[Any, str], counts: dict[Any, int]) -> list[FacetOut]:
        return [
            FacetOut(value=value, label=label, count=counts.get(value, 0))
            for value, label in labels.items()
        ]

    country_code = func.unnest(Job.countries).label("value")
    country_rows = await session.execute(
        select(country_code, func.count())
        .where(open_jobs)
        .group_by(country_code)
        .order_by(func.count().desc())
    )
    company_rows = await session.execute(
        with_details(select(Company.slug, Company.name, func.count(Job.id)), user.id)
        .select_from(Job)
        .where(counted, Company.id.is_not(None))
        .group_by(Company.id)
        .order_by(Company.name)
    )
    finnish = case(
        *(
            (JobRequirements.finnish.in_(verdicts), value)
            for value, verdicts in FINNISH_VERDICTS.items()
        )
    )
    fits = case(*((condition, value) for value, condition in FITS.items()))
    # A job can be of two kinds: "Data and Machine Learning Engineer".
    kind_rows = (
        await session.execute(
            with_details(
                select(*(func.count().filter(of_kinds(roles)) for _, roles in KINDS.values())),
                user.id,
            )
            .select_from(Job)
            .where(counted)
        )
    ).one()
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
        finnish=in_order(dict(FINNISH_LABELS), await count_by(finnish, counted)),
        kinds=[
            FacetOut(value=value, label=label, count=count)
            for (value, (label, _)), count in zip(KINDS.items(), kind_rows, strict=True)
        ],
        fits=in_order(dict(FIT_LABELS), await count_by(fits, counted)) if scored else [],
        feedback=in_order(dict(FEEDBACK_LABELS), await count_by(JobFeedback.verdict, open_jobs)),
        places=places,
        open_jobs=stats[0] or 0,
        company_count=stats[1] or 0,
        last_refreshed_at=stats[2],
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
    return await job_out(session, job_id, user.id)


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
    dependencies=[
        not_in_the_demo(
            "The demo doesn't open links. Paste the text of the ad instead, and you'll see how "
            "Mira fits."
        )
    ],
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
    return await job_out(session, job_id, user.id)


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
    return await job_out(session, job_id, user.id)


@router.delete(
    "/jobs/{job_id}",
    status_code=204,
    responses={
        404: {"model": ErrorOut, "description": "No such job"},
        409: {"model": ErrorOut, "description": "There's an application for it"},
    },
)
async def delete_job(job_id: int, user: CurrentUserDep, session: SessionDep) -> None:
    """Delete an ad this person pasted in. Jobs from boards can't be deleted."""
    job = await session.scalar(select(Job).where(Job.id == job_id, Job.added_by == user.id))
    if job is None:
        raise ApiError(404, "not_found", "We couldn't find that job among the ads you pasted.")
    if not await board.let_go(session, user.id, job_id):
        raise ApiError(
            409,
            "started",
            "You've started an application for this job. Remove that first, if you're sure.",
        )
    await session.delete(job)
    await session.commit()


@router.get("/companies")
async def list_companies(user: CurrentUserDep, session: SessionDep) -> list[CompanyOut]:
    """Every employer whose board we read, and how the last read went."""
    rows = await session.scalars(select(Company).order_by(Company.name))
    return [CompanyOut.model_validate(company) for company in rows]
