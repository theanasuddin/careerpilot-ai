"""What people tell us about the app, from any page."""

import uuid
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Header, Request

from careerpilot.api.problems import LIMIT, NOT_NOW
from careerpilot.api.schemas import ERROR_RESPONSES, MessageIn
from careerpilot.core.auth import CurrentUserDep, not_in_the_demo
from careerpilot.core.config import Settings
from careerpilot.core.db import SessionDep
from careerpilot.core.errors import ApiError
from careerpilot.db import repositories
from careerpilot.db.usage import DAILY_LIMITS, use_one
from careerpilot.emails.message import write_message
from careerpilot.emails.outbox import put

router = APIRouter(prefix="/messages", tags=["messages"])


@router.post(
    "",
    status_code=204,
    responses=ERROR_RESPONSES | NOT_NOW | LIMIT,
    dependencies=[not_in_the_demo("The demo can't send messages. With an account, you could.")],
)
async def write_to_us(
    body: MessageIn,
    user: CurrentUserDep,
    session: SessionDep,
    request: Request,
    user_agent: Annotated[str, Header()] = "",
) -> None:
    """An email to whoever looks after the app. It's stored first, so none gets lost."""
    settings: Settings = request.app.state.settings
    profile = await repositories.get_or_create_profile(session, user.id, user.email)
    if not (settings.can_email and settings.owner_email):
        raise ApiError(409, "emails_off", "CareerPilot can't send emails yet.")
    if not await use_one(session, user.id, "send_message"):
        most = DAILY_LIMITS["send_message"]
        raise ApiError(429, "daily_limit", f"You've sent {most} today. Try again tomorrow.")
    page = write_message(
        settings,
        message=body.message,
        name=profile.full_name,
        address=user.email,
        path=body.page,
        window=body.window,
        user_agent=user_agent,
        now=datetime.now(UTC),
    )
    key = f"message:{uuid.uuid4()}"
    await put(session, page, kind="message", key=key, user_id=user.id)
    await session.commit()
