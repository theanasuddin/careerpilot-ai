"""Data access. Every function takes the user's ID, so no query can read another user's rows."""

import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from careerpilot.db.models import Preferences, Profile


async def get_or_create_profile(
    session: AsyncSession, user_id: uuid.UUID, email: str | None
) -> Profile:
    """Return the user's profile, creating it (and default preferences) on first visit."""
    await session.execute(
        insert(Profile).values(user_id=user_id, email=email).on_conflict_do_nothing()
    )
    await session.execute(insert(Preferences).values(user_id=user_id).on_conflict_do_nothing())
    profile = (
        await session.execute(select(Profile).where(Profile.user_id == user_id))
    ).scalar_one()
    if email and profile.email != email:
        profile.email = email
        await session.flush()
        # The database has set a new time of change, which we don't know yet.
        await session.refresh(profile)
    await session.commit()
    return profile


async def get_preferences(session: AsyncSession, user_id: uuid.UUID) -> Preferences:
    return (
        await session.execute(select(Preferences).where(Preferences.user_id == user_id))
    ).scalar_one()


async def update_profile(
    session: AsyncSession, user_id: uuid.UUID, email: str | None, values: dict[str, Any]
) -> Profile:
    profile = await get_or_create_profile(session, user_id, email)
    for field, value in values.items():
        setattr(profile, field, value)
    await session.commit()
    await session.refresh(profile)
    return profile


async def update_preferences(
    session: AsyncSession, user_id: uuid.UUID, email: str | None, values: dict[str, Any]
) -> Preferences:
    await get_or_create_profile(session, user_id, email)
    preferences = await get_preferences(session, user_id)
    for field, value in values.items():
        setattr(preferences, field, value)
    await session.commit()
    await session.refresh(preferences)
    return preferences
