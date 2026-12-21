"""The signed-in user's own profile and job preferences."""

from fastapi import APIRouter

from careerpilot.api.schemas import (
    ERROR_RESPONSES,
    MeOut,
    PreferencesIn,
    PreferencesOut,
    ProfileIn,
    ProfileOut,
)
from careerpilot.core.auth import CurrentUserDep
from careerpilot.core.db import SessionDep
from careerpilot.db import repositories

router = APIRouter(prefix="/me", tags=["me"], responses=ERROR_RESPONSES)


@router.get("")
async def read_me(user: CurrentUserDep, session: SessionDep) -> MeOut:
    profile = await repositories.get_or_create_profile(session, user.id, user.email)
    preferences = await repositories.get_preferences(session, user.id)
    return MeOut(
        user_id=user.id,
        email=user.email,
        profile=ProfileOut.model_validate(profile),
        preferences=PreferencesOut.model_validate(preferences),
    )


@router.put("/profile")
async def replace_profile(body: ProfileIn, user: CurrentUserDep, session: SessionDep) -> ProfileOut:
    profile = await repositories.update_profile(session, user.id, user.email, body.model_dump())
    return ProfileOut.model_validate(profile)


@router.put("/preferences")
async def replace_preferences(
    body: PreferencesIn, user: CurrentUserDep, session: SessionDep
) -> PreferencesOut:
    preferences = await repositories.update_preferences(
        session, user.id, user.email, body.model_dump()
    )
    return PreferencesOut.model_validate(preferences)
