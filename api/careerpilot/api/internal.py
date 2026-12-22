"""Endpoints for the scheduler and for whoever looks after the app.

They need the secret in internal_settings, and they're left out of the public API docs.
"""

import hmac
from dataclasses import asdict
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Header, Request
from sqlalchemy import select

from careerpilot.core.db import SessionDep
from careerpilot.core.errors import ApiError
from careerpilot.db.models import InternalSetting
from careerpilot.documents.check import check_models
from careerpilot.tasks.tick import run_tick


async def _require_secret(
    session: SessionDep, x_tick_secret: Annotated[str | None, Header()] = None
) -> None:
    expected = await session.scalar(
        select(InternalSetting.value).where(InternalSetting.key == "tick_secret")
    )
    # What follows can take a while and doesn't need this connection.
    await session.close()
    if not expected or not x_tick_secret:
        raise ApiError(403, "forbidden", "Not allowed.")
    if not hmac.compare_digest(x_tick_secret.encode(), expected.encode()):
        raise ApiError(403, "forbidden", "Not allowed.")


router = APIRouter(
    prefix="/internal", include_in_schema=False, dependencies=[Depends(_require_secret)]
)


@router.post("/tick")
async def tick(request: Request) -> dict[str, Any]:
    """Run the scheduler once. Supabase Cron calls this every minute."""
    summary = await run_tick(request.app.state.sessionmaker, settings=request.app.state.settings)
    return asdict(summary)


@router.post("/check-models")
async def check(request: Request) -> list[dict[str, Any]]:
    """Ask every model about a made-up person, and say how each did."""
    return [asdict(result) for result in await check_models(request.app.state.settings)]
