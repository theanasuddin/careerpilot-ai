"""Browsing, importing and pasting jobs.

Jobs and employers are shared by everyone who signs in, except ads people paste in: those
are only theirs. Scores and feedback belong to one person.
"""

import uuid
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Query
from sqlalchemy import ColumnElement, and_, case, cast, func, literal, not_, or_, select
from sqlalchemy.dialects.postgresql import ARRAY, REGCONFIG
from sqlalchemy.types import Text

from careerpilot.api.job_views import (
    LANGUAGE_LABELS,
    JobRow,
    job_out,
    read_viewer,
    select_jobs,
    summary,
    visible_to,
    with_details,
)
from careerpilot.api.schemas import (
    ERROR_RESPONSES,
    CompanyOut,
    EmploymentType,
    ErrorOut,
    FacetOut,
    JobFiltersOut,
    JobImportIn,
    JobListOut,
    JobOut,
    JobPasteIn,
    JobSort,
    Places,
    Verdict,
    WorkMode,
)
from careerpilot.core.auth import CurrentUserDep
from careerpilot.core.db import SessionDep
from careerpilot.core.errors import ApiError
from careerpilot.db import repositories
from careerpilot.db.models import Company, Job, JobFeedback, JobRequirements, Match, Preferences
from careerpilot.db.usage import DAILY_LIMITS, use_one
from careerpilot.jobs.pasted import NotAnAd, add_pasted_ad
from careerpilot.jobs.reading import read_ads
from careerpilot.jobs.refresh import LinkImportError, import_job_link
from careerpilot.matching.score import POSSIBLE, STRONG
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
# The Finnish filter's choices, each covering one or two of the reader's verdicts.
FinnishChoice = Literal["not_asked", "plus", "needed"]
FINNISH_LABELS = {"not_asked": "Not asked for", "plus": "A plus", "needed": "Needed"}
FINNISH_VERDICTS: dict[str, tuple[str, ...]] = {
    "not_asked": ("not_mentioned", "not_required"),
    "plus": ("plus",),
    "needed": ("required", "likely"),
}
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
FITS: dict[Strength, tuple[str, ColumnElement[bool]]] = {
    "strong": ("Strong", Match.score >= STRONG),
    "possible": ("Possible", Match.score.between(POSSIBLE, STRONG - 1)),
    "weak": ("Weak", Match.score < POSSIBLE),
}
FEEDBACK_LABELS: dict[Verdict, str] = {"good": "Good match", "bad": "Not for me"}


@dataclass(frozen=True)
class _Filters:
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
    posted_within: int | None = None

    def conditions(self) -> list[ColumnElement[bool]]:
        """Everything but the person's places, for a query made with `with_details`."""
        found: list[ColumnElement[bool]] = [Job.closed_at.is_(None)]
        if self.q:
            query = _search_query(self.q)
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
            # Someone who picks an employer, or pastes in its ad, does want to see it.
            found.append(or_(Job.added_by.is_not(None), not_(at_companies(self.skipped))))
        if self.languages:
            found.append(Job.language.in_(self.languages))
        if self.finnish:
            verdicts = [verdict for choice in self.finnish for verdict in FINNISH_VERDICTS[choice]]
            found.append(JobRequirements.finnish.in_(verdicts))
        if self.kinds:
            roles = [role for kind in self.kinds for role in KINDS[kind][1]]
            found.append(JobRequirements.roles.op("&&")(cast(roles, ARRAY(Text))))
        if self.fits:
            found.append(or_(*(FITS[fit][1] for fit in self.fits)))
        if self.feedback:
            found.append(JobFeedback.verdict.in_(self.feedback))
        else:
            found.append(NOT_TURNED_DOWN)
        if self.posted_within:
            found.append(Job.listed_at >= datetime.now(UTC) - timedelta(days=self.posted_within))
        return found


NOT_TURNED_DOWN = JobFeedback.verdict.is_distinct_from("bad")


def at_companies(names: Iterable[str]) -> ColumnElement[bool]:
    """Jobs at these employers. "Siili" stands for Siili Solutions too."""
    employer = func.lower(Job.company_name)
    typed = [" ".join(name.lower().split()) for name in names]
    return or_(
        *(or_(employer == name, employer.startswith(f"{name} ", autoescape=True)) for name in typed)
    )


def _search_query(q: str) -> ColumnElement[Any]:
    return func.websearch_to_tsquery(cast(literal("english"), REGCONFIG), q)


async def _usual_places(session: SessionDep, user_id: uuid.UUID, *, scored: bool) -> Places:
    if not scored:
        # Without scores we don't know which jobs are in someone's places.
        return "all"
    only_mine = await session.scalar(
        select(Preferences.only_my_places).where(Preferences.user_id == user_id)
    )
    return "mine" if only_mine else "all"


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
    kind: Annotated[list[KindChoice], Query()] = [],  # noqa: B006
    fit: Annotated[list[Strength], Query()] = [],  # noqa: B006
    feedback: Annotated[list[Verdict], Query()] = [],  # noqa: B006
    posted_within: Annotated[int | None, Query(ge=1, le=90)] = None,
    places: Places | None = None,
    sort: JobSort | None = None,
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
    offset: Annotated[int, Query(ge=0, le=5000)] = 0,
) -> JobListOut:
    """Open jobs. The best match comes first, or the closest to the words when searching.

    Unless `places` says otherwise, jobs outside the person's places stay out, except when they
    pick a country themselves. Jobs they turned down only come up when `feedback` asks for them.
    """
    viewer = await read_viewer(session, user.id)
    scored = viewer.matcher is not None
    q = (q or "").strip() or None
    skipped = await session.scalar(
        select(Preferences.excluded_companies).where(Preferences.user_id == user.id)
    )
    filters = _Filters(
        q=q,
        countries=country,
        work_modes=work_mode,
        employment_types=employment_type,
        companies=company,
        skipped=skipped or [],
        languages=language,
        finnish=finnish,
        kinds=kind,
        fits=fit,
        feedback=feedback,
        posted_within=posted_within,
    )
    if not scored:
        places = "all"
    elif places is None:
        places = "all" if country else await _usual_places(session, user.id, scored=scored)
    conditions = filters.conditions()
    # A pasted ad is someone's own choice, wherever the job is.
    in_places = or_(Match.in_my_places, Job.added_by.is_not(None))
    everything, mine = (
        await session.execute(
            with_details(select(func.count(), func.count().filter(in_places)), user.id)
            .select_from(Job)
            .where(visible_to(user.id), *conditions)
        )
    ).one()
    if places == "mine":
        conditions.append(in_places)
    if sort is None or (sort == "fit" and not scored) or (sort == "search" and not q):
        sort = "search" if q else "fit" if scored else "new"
    order: list[ColumnElement[Any]] = [Job.listed_at.desc(), Job.id.desc()]
    if sort == "fit":
        order.insert(0, Match.score.desc().nulls_last())
    elif sort == "search" and q:
        order.insert(0, func.ts_rank_cd(Job.search_vector, _search_query(q)).desc())
    rows = await session.execute(
        select_jobs(user.id).where(*conditions).order_by(*order).limit(limit).offset(offset)
    )
    return JobListOut(
        items=[summary(JobRow(*row), viewer) for row in rows],
        total=mine if places == "mine" else everything,
        limit=limit,
        offset=offset,
        sort=sort,
        places=places,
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
        places = await _usual_places(session, user.id, scored=scored)
    open_jobs = and_(Job.closed_at.is_(None), visible_to(user.id))
    counted = open_jobs
    if places == "mine":
        counted = and_(open_jobs, or_(Match.in_my_places, Job.added_by.is_not(None)))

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
    fits = case(*((condition, value) for value, (_, condition) in FITS.items()))
    # A job can be of two kinds: "Data and Machine Learning Engineer".
    kind_rows = (
        await session.execute(
            with_details(
                select(
                    *(
                        func.count().filter(
                            JobRequirements.roles.op("&&")(cast(list(roles), ARRAY(Text)))
                        )
                        for _, roles in KINDS.values()
                    )
                ),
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
        fits=in_order(
            {value: label for value, (label, _) in FITS.items()}, await count_by(fits, counted)
        )
        if scored
        else [],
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
