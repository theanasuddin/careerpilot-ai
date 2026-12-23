from datetime import UTC, datetime

from fastapi import APIRouter, Request
from sqlalchemy import text

from careerpilot import __version__
from careerpilot.api.schemas import (
    DatabaseHealthOut,
    EmailsHealthOut,
    ErrorOut,
    HealthOut,
    SchedulerHealthOut,
)
from careerpilot.core.config import Settings
from careerpilot.core.db import SessionDep
from careerpilot.core.errors import ApiError
from careerpilot.emails.outbox import why_stuck
from careerpilot.tasks.trouble import SILENT, last_tick

router = APIRouter(tags=["health"])


@router.get("/health")
async def health(request: Request) -> HealthOut:
    settings: Settings = request.app.state.settings
    return HealthOut(status="ok", version=__version__, environment=settings.environment)


@router.get("/health/db")
async def database_health(session: SessionDep) -> DatabaseHealthOut:
    await session.execute(text("select 1"))
    return DatabaseHealthOut(status="ok")


@router.get(
    "/health/scheduler",
    responses={503: {"model": ErrorOut, "description": "It hasn't run for a while"}},
)
async def scheduler_health(session: SessionDep) -> SchedulerHealthOut:
    """Whether the scheduler still runs. Without it no job is new and no email goes out."""
    last_run = await last_tick(session)
    if last_run is None or last_run < datetime.now(UTC) - SILENT:
        since = f"since {last_run:%-d %B at %-H:%M} UTC" if last_run else "yet"
        raise ApiError(503, "scheduler_silent", f"The scheduler hasn't run {since}.")
    return SchedulerHealthOut(status="ok", last_run=last_run)


@router.get(
    "/health/emails",
    responses={503: {"model": ErrorOut, "description": "The last one didn't go out"}},
)
async def emails_health(session: SessionDep) -> EmailsHealthOut:
    """Whether emails go out. When they don't, the app can't write to anyone about it."""
    if why := await why_stuck(session, datetime.now(UTC)):
        raise ApiError(503, "emails_stuck", f"The last email didn't go out. {why}")
    return EmailsHealthOut(status="ok")
