from fastapi import APIRouter, Request
from sqlalchemy import text

from careerpilot import __version__
from careerpilot.api.schemas import DatabaseHealthOut, HealthOut
from careerpilot.core.config import Settings
from careerpilot.core.db import SessionDep

router = APIRouter(tags=["health"])


@router.get("/health")
async def health(request: Request) -> HealthOut:
    settings: Settings = request.app.state.settings
    return HealthOut(status="ok", version=__version__, environment=settings.environment)


@router.get("/health/db")
async def database_health(session: SessionDep) -> DatabaseHealthOut:
    await session.execute(text("select 1"))
    return DatabaseHealthOut(status="ok")
