"""The employers whose job boards we read, and adding others."""

import uuid

from fastapi import APIRouter
from sqlalchemy import func, select

from careerpilot.api.problems import Responses
from careerpilot.api.schemas import (
    ERROR_RESPONSES,
    CompanyIn,
    CompanyLookIn,
    CompanyLookOut,
    CompanyOut,
    ErrorOut,
    FoundCompanyOut,
    OpeningOut,
)
from careerpilot.core.auth import CurrentUserDep, not_in_the_demo
from careerpilot.core.db import SessionDep
from careerpilot.core.errors import ApiError
from careerpilot.core.limits import Limiter
from careerpilot.db import repositories
from careerpilot.db.models import Company
from careerpilot.db.usage import DAILY_LIMITS, use_one
from careerpilot.jobs.employers import (
    CannotAdd,
    FoundBoard,
    add_employer,
    company_with,
    look_up,
)
from careerpilot.jobs.refresh import board_of
from careerpilot.jobs.watchlist import teamtailor_hosts
from careerpilot.sources.base import make_client
from careerpilot.sources.urls import board_page, parse_board_url

router = APIRouter(prefix="/companies", tags=["companies"], responses=ERROR_RESPONSES)

# How often one person may have us ask around. One look can be three dozen questions to job boards.
_questions = Limiter(20, 60 * 60)
# How many of its jobs show whether it's the right employer.
EXAMPLES = 3
_IN_THE_DEMO = not_in_the_demo(
    "The demo stays with the employers it has. With an account you can add others."
)
_REFUSED: Responses = {
    409: {"model": ErrorOut, "description": "There's no room for it"},
    429: {"model": ErrorOut, "description": "That's enough for now"},
    502: {"model": ErrorOut, "description": "The job board couldn't be read"},
}


@router.get("")
async def list_companies(user: CurrentUserDep, session: SessionDep) -> list[CompanyOut]:
    """Every employer whose board we read, and how the last read went."""
    rows = await session.scalars(select(Company).order_by(func.lower(Company.name)))
    return [_out(company) for company in rows]


@router.post("/look", responses=_REFUSED, dependencies=[_IN_THE_DEMO])
async def look_for_company(
    body: CompanyLookIn, user: CurrentUserDep, session: SessionDep
) -> CompanyLookOut:
    """Find an employer's job board by its name, or by the address of its careers page."""
    _count_question(user.id)
    try:
        async with make_client() as client:
            there = await look_up(session, client, body.what)
    except CannotAdd as exc:
        raise ApiError(exc.status, exc.code, str(exc), field="what") from exc
    return CompanyLookOut(
        known=[_out(company) for company in there.known],
        found=[_found(each) for each in there.found],
    )


@router.post("", responses=_REFUSED, dependencies=[_IN_THE_DEMO])
async def add_company(body: CompanyIn, user: CurrentUserDep, session: SessionDep) -> CompanyOut:
    """Read this job board from now on. Everyone sees its jobs."""
    board = parse_board_url(body.url, teamtailor_hosts())
    if board is None:
        raise ApiError(
            422,
            "unsupported_link",
            "We can read job boards on Greenhouse, Lever, Ashby, Recruitee and Teamtailor.",
            field="url",
        )
    if company := await company_with(session, board):
        return _out(company)
    _count_question(user.id)
    await repositories.get_or_create_profile(session, user.id, user.email)
    if not await use_one(session, user.id, "add_employer"):
        said = f"You've added {DAILY_LIMITS['add_employer']} employers today. Try again tomorrow."
        raise ApiError(429, "daily_limit", said)
    try:
        async with make_client() as client:
            company = await add_employer(session, client, board)
    except CannotAdd as exc:
        raise ApiError(exc.status, exc.code, str(exc)) from exc
    await session.commit()
    return _out(company)


def _count_question(user_id: uuid.UUID) -> None:
    if wait := _questions.wait_for(str(user_id)):
        said = f"You've looked for {_questions.most} employers within an hour."
        raise ApiError(429, "too_many", f"{said} Try again a little later.", retry_after=wait)


def _out(company: Company) -> CompanyOut:
    return CompanyOut(
        id=company.id,
        slug=company.slug,
        name=company.name,
        ats=company.ats,
        page=board_page(board_of(company)),
        open_jobs=company.open_jobs,
        last_success_at=company.last_success_at,
        last_error=company.last_error,
    )


def _found(each: FoundBoard) -> FoundCompanyOut:
    titles = list({job.title: job for job in each.jobs}.values())
    # Boards sort them by title or by team, so the first few would all be alike.
    examples = titles[:: max(1, len(titles) // EXAMPLES)][:EXAMPLES]
    return FoundCompanyOut(
        name=each.name,
        ats=each.board.ats,
        page=board_page(each.board),
        open_jobs=len(each.jobs),
        examples=[
            OpeningOut(title=job.title, place=job.locations[0] if job.locations else None)
            for job in examples
        ],
    )
