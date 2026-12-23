"""The numbers behind the Insights page."""

from fastapi import APIRouter

from careerpilot.api.schemas import ERROR_RESPONSES, InsightsOut, MarketOut, ProgressOut
from careerpilot.core.auth import CurrentUserDep
from careerpilot.core.db import SessionDep
from careerpilot.insights.market import read_market
from careerpilot.insights.progress import read_progress
from careerpilot.jobs.search import read_viewer

router = APIRouter(tags=["insights"], responses=ERROR_RESPONSES)


@router.get("/insights")
async def read_insights(user: CurrentUserDep, session: SessionDep) -> InsightsOut:
    """What the jobs within reach ask for, and how far the person's own applications got."""
    market = await read_market(session, await read_viewer(session, user.id))
    return InsightsOut(
        market=MarketOut.model_validate(market) if market else None,
        progress=ProgressOut.model_validate(await read_progress(session, user.id)),
    )
