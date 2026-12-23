"""What people say about their matches, and what a model says about one."""

from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi import APIRouter, Request
from sqlalchemy import and_, case, delete, func, not_, or_, select
from sqlalchemy.dialects.postgresql import insert

from careerpilot.api.job_views import find_job, summary
from careerpilot.api.schemas import (
    ERROR_RESPONSES,
    ApplicationRefOut,
    BestMatchesOut,
    ErrorOut,
    ExplanationOut,
    FeedbackIn,
    FeedbackOut,
)
from careerpilot.applications import board
from careerpilot.core.auth import CurrentUserDep
from careerpilot.core.db import SessionDep
from careerpilot.core.errors import ApiError
from careerpilot.db import repositories
from careerpilot.db.models import Application, Job, JobFeedback, Match, Preferences
from careerpilot.db.usage import DAILY_LIMITS, give_back, use_one
from careerpilot.jobs.search import (
    FITS,
    NOT_TURNED_DOWN,
    TAKES_APPLICATIONS,
    JobRow,
    at_companies,
    read_viewer,
    select_jobs,
    with_details,
)
from careerpilot.jobs.visible import listed_for
from careerpilot.llm.router import NoModelAvailable
from careerpilot.matching import explain
from careerpilot.matching.score import POSSIBLE
from careerpilot.profile import store
from careerpilot.scout.round import last_round, picked_in

router = APIRouter(tags=["matches"], responses=ERROR_RESPONSES)

BEST = 5
# Someone with a dozen open jobs would otherwise fill the list on their own.
BEST_PER_EMPLOYER = 2
NEW_DAYS = 3
# Some employers keep an ad open for years. It may be a fine job, but it isn't today's news.
LONG_OPEN = timedelta(days=365)

_NO_JOB: dict[int | str, dict[str, Any]] = {404: {"model": ErrorOut, "description": "No such job"}}


@router.get("/matches/best")
async def best_matches(user: CurrentUserDep, session: SessionDep) -> BestMatchesOut:
    """The best open jobs that the person hasn't said anything about yet. Those that today's
    round picked are shown above them, so they're not in here again."""
    viewer = await read_viewer(session, user.id)
    if viewer.matcher is None:
        return BestMatchesOut(
            scored=False, items=[], strong=0, possible=0, strong_left=0, new_strong=0,
            new_days=NEW_DAYS, long_open=0,
        )  # fmt: skip
    skipped, only_mine = (
        await session.execute(
            select(Preferences.excluded_companies, Preferences.only_my_places).where(
                Preferences.user_id == user.id
            )
        )
    ).one()
    worth_a_look = [
        Job.closed_at.is_(None),
        TAKES_APPLICATIONS,
        listed_for(user.id),
        NOT_TURNED_DOWN,
        Match.score >= POSSIBLE,
    ]
    if only_mine:
        worth_a_look.append(or_(Match.in_my_places, Job.added_by.is_not(None)))
    if skipped:
        worth_a_look.append(or_(Job.added_by.is_not(None), not_(at_companies(skipped))))
    strong = FITS["strong"]
    now = datetime.now(UTC)
    recent = Job.first_seen_at >= now - timedelta(days=NEW_DAYS)
    unseen = and_(JobFeedback.job_id.is_(None), Application.id.is_(None))
    long_open = Job.listed_at < now - LONG_OPEN
    counts = (
        await session.execute(
            with_details(
                select(
                    func.count().filter(strong),
                    func.count().filter(FITS["possible"]),
                    func.count().filter(and_(strong, unseen)),
                    func.count().filter(and_(strong, recent)),
                    func.count().filter(and_(strong, long_open)),
                ),
                user.id,
            )
            .select_from(Job)
            .where(*worth_a_look)
        )
    ).one()
    best_first = (
        case((strong, 0), else_=1),
        case((long_open, 1), else_=0),
        Match.score.desc(),
        Job.listed_at.desc(),
        Job.id.desc(),
    )
    picked = picked_in(await last_round(session, user.id))
    ranked = (
        with_details(
            select(
                Job.id,
                func.row_number()
                .over(partition_by=func.lower(Job.company_name), order_by=best_first)
                .label("place"),
            ),
            user.id,
        )
        .where(*worth_a_look, unseen, Job.id.not_in(picked))
        .subquery()
    )
    rows = await session.execute(
        select_jobs(user.id)
        .join(ranked, ranked.c.id == Job.id)
        .where(ranked.c.place <= BEST_PER_EMPLOYER)
        .order_by(*best_first)
        .limit(BEST)
    )
    return BestMatchesOut(
        scored=True,
        items=[summary(JobRow(*row), viewer) for row in rows],
        strong=counts[0],
        possible=counts[1],
        strong_left=counts[2],
        new_strong=counts[3],
        new_days=NEW_DAYS,
        long_open=counts[4],
    )


@router.put("/jobs/{job_id}/feedback", responses=_NO_JOB)
async def give_feedback(
    job_id: int, body: FeedbackIn, user: CurrentUserDep, session: SessionDep
) -> FeedbackOut:
    """Call a job a good match, or say it isn't one. That hides it from the lists, and takes
    it off the person's own."""
    await repositories.get_or_create_profile(session, user.id, user.email)
    await find_job(session, job_id, user.id)
    reasons = list(dict.fromkeys(body.reasons)) if body.verdict == "bad" else []
    values = {"verdict": body.verdict, "reasons": reasons}
    await session.execute(
        insert(JobFeedback)
        .values(user_id=user.id, job_id=job_id, **values)
        .on_conflict_do_update(
            index_elements=["user_id", "job_id"], set_=values | {"updated_at": func.now()}
        )
    )
    if body.verdict == "bad":
        await board.let_go(session, user.id, job_id)
    await session.commit()
    return FeedbackOut.model_validate(values)


@router.delete("/jobs/{job_id}/feedback", status_code=204)
async def take_back_feedback(job_id: int, user: CurrentUserDep, session: SessionDep) -> None:
    await session.execute(
        delete(JobFeedback).where(JobFeedback.user_id == user.id, JobFeedback.job_id == job_id)
    )
    await session.commit()


@router.put("/jobs/{job_id}/saved", responses=_NO_JOB)
async def save_job(job_id: int, user: CurrentUserDep, session: SessionDep) -> ApplicationRefOut:
    """Put a job on the person's list, as an application they haven't sent. One that's there
    already stays as it is."""
    await repositories.get_or_create_profile(session, user.id, user.email)
    await find_job(session, job_id, user.id)
    application = await board.keep(session, user.id, job_id)
    # Someone who saves a job they had turned down has changed their mind.
    await session.execute(
        delete(JobFeedback).where(
            JobFeedback.user_id == user.id,
            JobFeedback.job_id == job_id,
            JobFeedback.verdict == "bad",
        )
    )
    await session.commit()
    return ApplicationRefOut.model_validate(application)


@router.delete(
    "/jobs/{job_id}/saved",
    status_code=204,
    responses={409: {"model": ErrorOut, "description": "There's something in its application"}},
)
async def unsave_job(job_id: int, user: CurrentUserDep, session: SessionDep) -> None:
    """Take a job off the list. One with anything in its application has to be removed there."""
    off = await board.let_go(session, user.id, job_id)
    await session.commit()
    if not off:
        raise ApiError(
            409,
            "started",
            "You've started on this application. Remove it from its own page if you're sure.",
        )


@router.post(
    "/jobs/{job_id}/explanation",
    responses={
        **_NO_JOB,
        409: {"model": ErrorOut, "description": "There's nothing to compare yet"},
        429: {"model": ErrorOut, "description": "Today's explanations are used up"},
        502: {"model": ErrorOut, "description": "The answer didn't hold up"},
        503: {"model": ErrorOut, "description": "Every model is busy"},
    },
)
async def explain_match(
    request: Request, job_id: int, user: CurrentUserDep, session: SessionDep
) -> ExplanationOut:
    """Have a model put the match in words. Takes a few seconds the first time."""
    viewer = await read_viewer(session, user.id)
    row = await find_job(session, job_id, user.id)
    if viewer.matcher is None:
        raise ApiError(409, "no_profile", "Add your CV first, so there's something to compare.")
    if row.found is None:
        raise ApiError(409, "not_read", "We haven't read this ad yet. Try again in a minute.")
    person = viewer.matcher.person
    parts = await store.read_parts(session, user.id)
    sources = explain.read_sources(row.job, row.found, person, parts)
    if said := await explain.stored(session, user.id, job_id, sources):
        return ExplanationOut.model_validate(said)
    if user.in_demo:
        raise ApiError(
            403,
            "demo",
            "The demo asks no models, so only Mira's best matches and the jobs on her board are "
            "put into words. Every job has its score and what it's made of.",
        )
    if not await use_one(session, user.id, "explain_match"):
        raise ApiError(
            429,
            "daily_limit",
            f"You've had {DAILY_LIMITS['explain_match']} matches explained today. "
            "Try again tomorrow.",
        )
    try:
        said = await explain.explain(
            session, request.app.state.settings, user.id, job_id, person, sources
        )
    except NoModelAvailable as exc:
        await give_back(session, user.id, "explain_match")
        await session.commit()
        raise ApiError(
            503, "models_busy", "The free models are busy right now. Try again in a few minutes."
        ) from exc
    except explain.NothingToSay as exc:
        raise ApiError(
            502,
            "nothing_held_up",
            "The model's answer didn't match the ad and your profile, so we threw it away. "
            "Try again.",
        ) from exc
    return ExplanationOut.model_validate(said)
