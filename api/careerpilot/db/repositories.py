"""Data access. Whatever belongs to someone needs their ID, so no query can read another
person's rows."""

import uuid
from datetime import timedelta
from typing import Any

from sqlalchemy import ColumnElement, func, or_, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from careerpilot.account import sign_ins
from careerpilot.db.models import InternalSetting, Preferences, Profile


async def get_or_create_profile(
    session: AsyncSession, user_id: uuid.UUID, email: str | None
) -> Profile:
    """Return the user's profile, creating it (and default preferences) on first visit. A tab
    that's still open doesn't bring a deleted account back."""
    theirs = select(Profile).where(Profile.user_id == user_id)
    profile = await session.scalar(theirs)
    if profile is None:
        if not await sign_ins.is_known(session, user_id):
            raise sign_ins.deleted()
        await session.execute(
            insert(Profile).values(user_id=user_id, email=email).on_conflict_do_nothing()
        )
        await session.execute(insert(Preferences).values(user_id=user_id).on_conflict_do_nothing())
        profile = (await session.execute(theirs)).scalar_one()
    if email and profile.email != email:
        profile.email = email
        await session.flush()
        # The database has set a new time of change, which we don't know yet.
        await session.refresh(profile)
    await session.commit()
    return profile


async def mark_seen(session: AsyncSession, user_id: uuid.UUID) -> None:
    """They have the app open. Noted once an hour, and it doesn't count as a change to the
    profile, which would have every job scored again."""
    await session.execute(
        update(Profile)
        .where(
            Profile.user_id == user_id,
            or_(
                Profile.last_seen_at.is_(None),
                Profile.last_seen_at < func.now() - timedelta(hours=1),
            ),
        )
        .values(last_seen_at=func.now(), updated_at=Profile.updated_at)
        .execution_options(synchronize_session=False)
    )
    await session.commit()


async def get_preferences(session: AsyncSession, user_id: uuid.UUID) -> Preferences:
    return (
        await session.execute(select(Preferences).where(Preferences.user_id == user_id))
    ).scalar_one()


async def preferences_by_email_token(session: AsyncSession, token: uuid.UUID) -> Preferences | None:
    """For the link in an email, which works without signing in."""
    return await session.scalar(select(Preferences).where(Preferences.email_token == token))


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


async def save_quietly(
    session: AsyncSession, whose: ColumnElement[bool], values: dict[str, Any]
) -> Preferences | None:
    """Preferences that no score depends on. It doesn't count as a change to them, which would
    have every job scored again. Commits."""
    saved = await session.scalar(
        update(Preferences)
        .where(whose)
        .values(**values, updated_at=Preferences.updated_at)
        .returning(Preferences)
        .execution_options(populate_existing=True)
    )
    await session.commit()
    return saved


async def read_setting(session: AsyncSession, key: str) -> str | None:
    """What the app remembers for itself."""
    return await session.scalar(select(InternalSetting.value).where(InternalSetting.key == key))


async def write_setting(session: AsyncSession, key: str, value: str) -> None:
    await session.execute(
        insert(InternalSetting)
        .values(key=key, value=value)
        .on_conflict_do_update(
            index_elements=["key"], set_={"value": value, "updated_at": func.now()}
        )
    )
