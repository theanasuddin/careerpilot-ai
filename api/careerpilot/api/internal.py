"""Endpoints that only the scheduler calls. They're left out of the public API docs."""

import hmac
from dataclasses import asdict
from typing import Annotated, Any

from fastapi import APIRouter, Header, Request
from sqlalchemy import select

from careerpilot.core.db import SessionDep
from careerpilot.core.errors import ApiError
from careerpilot.db.models import InternalSetting
from careerpilot.tasks.tick import run_tick

router = APIRouter(prefix="/internal", include_in_schema=False)


@router.post("/tick")
async def tick(
    request: Request,
    session: SessionDep,
    x_tick_secret: Annotated[str | None, Header()] = None,
) -> dict[str, Any]:
    """Run the scheduler once. Supabase Cron sends the secret stored in internal_settings."""
    expected = await session.scalar(
        select(InternalSetting.value).where(InternalSetting.key == "tick_secret")
    )
    await session.close()
    if not expected or not x_tick_secret:
        raise ApiError(403, "forbidden", "Not allowed.")
    if not hmac.compare_digest(x_tick_secret.encode(), expected.encode()):
        raise ApiError(403, "forbidden", "Not allowed.")
    summary = await run_tick(request.app.state.sessionmaker, settings=request.app.state.settings)
    return asdict(summary)
