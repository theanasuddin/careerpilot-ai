"""What we email people: what they want to hear, one to try, and the page behind the link that
stops them."""

import uuid

from fastapi import APIRouter, Request

from careerpilot.agent.answer import JobNote
from careerpilot.api.problems import LIMIT, NONE, NOT_NOW, Responses
from careerpilot.api.schemas import (
    ERROR_RESPONSES,
    EmailSettingsIn,
    EmailSettingsOut,
    EmailSwitches,
    ErrorOut,
    LastEmailOut,
)
from careerpilot.core.auth import CurrentUserDep, not_in_the_demo
from careerpilot.core.config import Settings
from careerpilot.core.db import SessionDep
from careerpilot.core.errors import ApiError
from careerpilot.db import repositories
from careerpilot.db.models import Preferences
from careerpilot.db.usage import DAILY_LIMITS, give_back, left_today, use_one
from careerpilot.emails.daily import write_sample
from careerpilot.emails.outbox import send_now
from careerpilot.emails.send import NotSent
from careerpilot.emails.wishes import is_a_timezone, last_email
from careerpilot.jobs.search import read_viewer
from careerpilot.scout.round import last_round

router = APIRouter(prefix="/emails", tags=["emails"])

NOT_SENT: Responses = {502: {"model": ErrorOut, "description": "The mail server didn't take it"}}


async def _out(session: SessionDep, settings: Settings, user: CurrentUserDep) -> EmailSettingsOut:
    wants = await repositories.get_preferences(session, user.id)
    last = await last_email(session, user.id)
    return EmailSettingsOut(
        daily=wants.digest_enabled,
        hour=wants.digest_hour,
        timezone=wants.timezone,
        alerts=wants.alerts_enabled,
        alerts_from=wants.alert_threshold,
        available=settings.can_email,
        address=user.email,
        last=LastEmailOut.model_validate(last) if last else None,
        tries_left=await left_today(session, user.id, "try_email"),
    )


@router.get("/settings", responses=ERROR_RESPONSES)
async def read_settings(
    user: CurrentUserDep, session: SessionDep, request: Request
) -> EmailSettingsOut:
    await repositories.get_or_create_profile(session, user.id, user.email)
    return await _out(session, request.app.state.settings, user)


@router.put("/settings", responses=ERROR_RESPONSES)
async def save_settings(
    body: EmailSettingsIn, user: CurrentUserDep, session: SessionDep, request: Request
) -> EmailSettingsOut:
    await repositories.get_or_create_profile(session, user.id, user.email)
    if not await is_a_timezone(session, body.timezone):
        raise ApiError(422, "invalid_input", "We don't know that time zone.", field="timezone")
    values = {
        "digest_enabled": body.daily,
        "digest_hour": body.hour,
        "timezone": body.timezone,
        "alerts_enabled": body.alerts,
        "alert_threshold": body.alerts_from,
    }
    await repositories.save_quietly(session, Preferences.user_id == user.id, values)
    return await _out(session, request.app.state.settings, user)


@router.post(
    "/try",
    responses=ERROR_RESPONSES | NOT_NOW | LIMIT | NOT_SENT,
    dependencies=[not_in_the_demo("The demo has no address to send an email to.")],
)
async def send_me_one(
    user: CurrentUserDep, session: SessionDep, request: Request
) -> EmailSettingsOut:
    """Today's email, right away, to see that it arrives and what it looks like."""
    settings: Settings = request.app.state.settings
    await repositories.get_or_create_profile(session, user.id, user.email)
    if not settings.can_email:
        raise ApiError(409, "emails_off", "CareerPilot can't send emails yet.")
    if not await use_one(session, user.id, "try_email"):
        said = f"You've had {DAILY_LIMITS['try_email']} of these today. Try again tomorrow."
        raise ApiError(429, "daily_limit", said)
    round_ = await last_round(session, user.id)
    answer = round_.answer if round_ else None
    page = await write_sample(
        session,
        settings,
        await read_viewer(session, user.id),
        notes=[JobNote(**note) for note in answer["jobs"]] if answer else [],
        chat_id=round_.chat_id if round_ else None,
    )
    try:
        await send_now(session, settings, page, user.id)
    except NotSent as exc:
        await give_back(session, user.id, "try_email")
        await session.commit()
        raise ApiError(502, "not_sent", f"It didn't go out. {exc}") from exc
    return await _out(session, settings, user)


# The page behind the link in an email. It works without signing in, so it says no more than
# what's on, and opening it changes nothing.


@router.get("/off/{token}", responses=NONE)
async def read_switches(token: uuid.UUID, session: SessionDep) -> EmailSwitches:
    return _switches(await repositories.preferences_by_email_token(session, token))


@router.put("/off/{token}", responses=NONE)
async def save_switches(
    token: uuid.UUID, body: EmailSwitches, session: SessionDep
) -> EmailSwitches:
    values = {"digest_enabled": body.daily, "alerts_enabled": body.alerts}
    whose = Preferences.email_token == token
    return _switches(await repositories.save_quietly(session, whose, values))


def _switches(wants: Preferences | None) -> EmailSwitches:
    if wants is None:
        raise ApiError(404, "not_found", "This link doesn't work any more.")
    return EmailSwitches(daily=wants.digest_enabled, alerts=wants.alerts_enabled)
