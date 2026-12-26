"""Reading and replacing parts of someone's profile."""

import uuid
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import Any

from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from landswell.db.models import Profile, ProfileItem, ProfileLanguage, ProfileSkill
from landswell.profile.shapes import (
    MAX_SKILLS,
    ItemKind,
    OwnSection,
    ProfileItemIn,
    SpokenLanguage,
    Story,
    tidy_skills,
)


@dataclass(frozen=True)
class ProfileParts:
    items: Sequence[ProfileItem]
    skills: Sequence[ProfileSkill]
    languages: Sequence[ProfileLanguage]


async def read_parts(session: AsyncSession, user_id: uuid.UUID) -> ProfileParts:
    items = await session.scalars(
        select(ProfileItem)
        .where(ProfileItem.user_id == user_id)
        .order_by(ProfileItem.kind, ProfileItem.position)
    )
    skills = await session.scalars(
        select(ProfileSkill)
        .where(ProfileSkill.user_id == user_id)
        .order_by(ProfileSkill.position, ProfileSkill.slug)
    )
    languages = await session.scalars(
        select(ProfileLanguage)
        .where(ProfileLanguage.user_id == user_id)
        .order_by(ProfileLanguage.position)
    )
    return ProfileParts(items.all(), skills.all(), languages.all())


async def replace_items(
    session: AsyncSession, user_id: uuid.UUID, kind: ItemKind, items: Iterable[ProfileItemIn]
) -> None:
    """The person's list of one kind becomes exactly this one. The caller commits."""
    await session.execute(
        delete(ProfileItem).where(ProfileItem.user_id == user_id, ProfileItem.kind == kind)
    )
    session.add_all(
        ProfileItem(user_id=user_id, kind=kind, position=position, **item.model_dump())
        for position, item in enumerate(items)
    )
    await touch(session, user_id)


async def replace_skills(session: AsyncSession, user_id: uuid.UUID, names: list[str]) -> None:
    await session.execute(delete(ProfileSkill).where(ProfileSkill.user_id == user_id))
    session.add_all(
        ProfileSkill(user_id=user_id, slug=slug, name=name, position=position)
        for position, (slug, name) in enumerate(tidy_skills(names)[:MAX_SKILLS])
    )
    await touch(session, user_id)


async def replace_languages(
    session: AsyncSession, user_id: uuid.UUID, languages: Iterable[SpokenLanguage]
) -> None:
    await session.execute(delete(ProfileLanguage).where(ProfileLanguage.user_id == user_id))
    levels = {language.code: language.level for language in languages}
    session.add_all(
        ProfileLanguage(user_id=user_id, code=code, level=level, position=position)
        for position, (code, level) in enumerate(levels.items())
    )
    await touch(session, user_id)


async def replace_own_sections(
    session: AsyncSession, user_id: uuid.UUID, sections: Iterable[OwnSection]
) -> None:
    """The caller commits."""
    await _save_quietly(session, user_id, own_sections=[each.model_dump() for each in sections])


async def replace_stories(
    session: AsyncSession, user_id: uuid.UUID, stories: Iterable[Story]
) -> None:
    """The caller commits."""
    await _save_quietly(session, user_id, stories=[each.model_dump() for each in stories])


async def _save_quietly(session: AsyncSession, user_id: uuid.UUID, **values: Any) -> None:
    """No score depends on these, so nothing else is out of date."""
    await session.execute(
        update(Profile)
        .where(Profile.user_id == user_id)
        .values(**values, updated_at=Profile.updated_at)
        .execution_options(synchronize_session=False)
    )


async def touch(session: AsyncSession, user_id: uuid.UUID) -> None:
    """Something about them changed, so what's worked out from it is out of date."""
    await session.execute(
        update(Profile)
        .where(Profile.user_id == user_id)
        .values(updated_at=func.now())
        .execution_options(synchronize_session=False)
    )
