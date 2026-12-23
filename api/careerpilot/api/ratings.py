"""Rating a sample of jobs, and what the ratings say about the scores."""

from datetime import UTC, datetime

from fastapi import APIRouter, Request
from sqlalchemy import delete, select

from careerpilot.api.schemas import (
    ERROR_RESPONSES,
    ErrorOut,
    RatingIn,
    RatingReportOut,
    RatingsOut,
    SampledJobOut,
)
from careerpilot.core.auth import CurrentUserDep, not_in_the_demo
from careerpilot.core.db import SessionDep
from careerpilot.core.errors import ApiError
from careerpilot.db.models import JobRating
from careerpilot.jobs.search import read_viewer
from careerpilot.matching.rating import ENOUGH, make_report, make_sample, rate

router = APIRouter(prefix="/ratings", tags=["ratings"], responses=ERROR_RESPONSES)


async def _ratings(session: SessionDep, user: CurrentUserDep) -> RatingsOut:
    rows = await session.execute(
        select(JobRating.job_id, JobRating.rating)
        .where(JobRating.user_id == user.id)
        .order_by(JobRating.position)
    )
    return RatingsOut(
        jobs=[SampledJobOut.model_validate(row, from_attributes=True) for row in rows],
        enough=ENOUGH,
    )


@router.get("")
async def read_ratings(user: CurrentUserDep, session: SessionDep) -> RatingsOut:
    """The sample in the order to rate it. Empty until one is made."""
    return await _ratings(session, user)


@router.post(
    "",
    responses={409: {"model": ErrorOut, "description": "There are no scores yet"}},
    dependencies=[
        not_in_the_demo(
            "Ratings tell us how good the scores are. That takes people who are really looking for "
            "a job, so the demo doesn't keep any."
        )
    ],
)
async def start_rating(request: Request, user: CurrentUserDep, session: SessionDep) -> RatingsOut:
    """Choose the jobs to rate. This drops an earlier sample and its ratings."""
    viewer = await read_viewer(session, user.id)
    if viewer.matcher is None:
        raise ApiError(409, "no_profile", "Add your CV first, so that jobs have scores to check.")
    await make_sample(session, request.app.state.settings, user.id)
    return await _ratings(session, user)


@router.put(
    "/{job_id}",
    status_code=204,
    responses={404: {"model": ErrorOut, "description": "The job isn't in the sample"}},
)
async def rate_job(job_id: int, body: RatingIn, user: CurrentUserDep, session: SessionDep) -> None:
    if not await rate(session, user.id, job_id, body.rating, datetime.now(UTC)):
        raise ApiError(404, "not_found", "That job isn't one of those you're rating.")
    await session.commit()


@router.delete("", status_code=204)
async def drop_ratings(user: CurrentUserDep, session: SessionDep) -> None:
    await session.execute(delete(JobRating).where(JobRating.user_id == user.id))
    await session.commit()


@router.get("/report")
async def read_report(
    request: Request, user: CurrentUserDep, session: SessionDep
) -> RatingReportOut | None:
    """How well the scores agree with the ratings. Null while there are too few."""
    viewer = await read_viewer(session, user.id)
    if viewer.matcher is None:
        return None
    report = await make_report(session, request.app.state.settings, user.id, viewer.matcher)
    return RatingReportOut.model_validate(report) if report else None
