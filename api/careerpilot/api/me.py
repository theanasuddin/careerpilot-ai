"""The signed-in user's own profile and job preferences, and everything we keep about them."""

import logging
from typing import Any

from fastapi import APIRouter, Request

from careerpilot.account.deletion import delete_account
from careerpilot.account.export import everything_about
from careerpilot.api.schemas import (
    ERROR_RESPONSES,
    ErrorOut,
    MeOut,
    PreferencesIn,
    PreferencesOut,
    ProfileIn,
    ProfileOut,
    ScoringIn,
    ScoringOut,
    Weights,
)
from careerpilot.core.auth import CurrentUserDep, not_in_the_demo
from careerpilot.core.db import SessionDep
from careerpilot.core.errors import ApiError
from careerpilot.db import repositories
from careerpilot.db.models import Preferences
from careerpilot.documents.storage import CvStorage, StorageError
from careerpilot.matching.person import DEFAULT_WEIGHTS

log = logging.getLogger(__name__)

router = APIRouter(prefix="/me", tags=["me"], responses=ERROR_RESPONSES)


def _scoring(preferences: Preferences) -> ScoringOut:
    return ScoringOut(
        weights=Weights(**(DEFAULT_WEIGHTS | preferences.weights)),
        limit_language=preferences.limit_language,
        limit_level=preferences.limit_level,
        limit_role=preferences.limit_role,
        limit_skills=preferences.limit_skills,
        only_my_places=preferences.only_my_places,
        usual_weights=Weights(**DEFAULT_WEIGHTS),
    )


@router.get("")
async def read_me(user: CurrentUserDep, session: SessionDep) -> MeOut:
    profile = await repositories.get_or_create_profile(session, user.id, user.email)
    await repositories.mark_seen(session, user.id)
    preferences = await repositories.get_preferences(session, user.id)
    return MeOut(
        user_id=user.id,
        email=user.email,
        profile=ProfileOut.model_validate(profile),
        preferences=PreferencesOut.model_validate(preferences),
        scoring=_scoring(preferences),
    )


@router.get("/export")
async def export_me(user: CurrentUserDep, session: SessionDep) -> dict[str, Any]:
    """Everything we keep about them. The CV files themselves are under /documents."""
    return await everything_about(session, user.id)


@router.delete(
    "",
    status_code=204,
    dependencies=[
        not_in_the_demo("Mira's account stays. Leave the demo, and your copy of it is deleted.")
    ],
    responses={502: {"model": ErrorOut, "description": "Storage didn't delete the files"}},
)
async def delete_me(request: Request, user: CurrentUserDep, session: SessionDep) -> None:
    """The account and everything in it, for good."""
    storage = CvStorage(request.app.state.settings, user.access_token)
    try:
        await delete_account(session, storage, user.id)
    except StorageError as exc:
        log.error("Could not delete someone's files: %s", exc)
        raise ApiError(
            502,
            "storage_unavailable",
            "We couldn't delete your CV files, so your account is still here. Try again in a "
            "minute.",
        ) from exc


@router.put("/profile")
async def replace_profile(body: ProfileIn, user: CurrentUserDep, session: SessionDep) -> ProfileOut:
    profile = await repositories.update_profile(session, user.id, user.email, body.values())
    return ProfileOut.model_validate(profile)


@router.put("/preferences")
async def replace_preferences(
    body: PreferencesIn, user: CurrentUserDep, session: SessionDep
) -> PreferencesOut:
    preferences = await repositories.update_preferences(
        session, user.id, user.email, body.model_dump()
    )
    return PreferencesOut.model_validate(preferences)


@router.put("/scoring")
async def replace_scoring(body: ScoringIn, user: CurrentUserDep, session: SessionDep) -> ScoringOut:
    """How scores are made. Kept apart from the preferences, so that saving one form doesn't
    undo what another tab saved in the other."""
    values = body.model_dump()
    # Only what differs, so that people who changed one weight still get better usual ones.
    values["weights"] = {
        part: weight
        for part, weight in body.weights.model_dump().items()
        if weight != DEFAULT_WEIGHTS[part]
    }
    preferences = await repositories.update_preferences(session, user.id, user.email, values)
    return _scoring(preferences)
