"""The structured profile: what a CV says, checked and edited by its owner."""

from fastapi import APIRouter

from landswell.api.schemas import (
    ERROR_RESPONSES,
    FullProfileOut,
    ItemsIn,
    LanguageOut,
    LanguagesIn,
    OwnSectionOut,
    OwnSectionsIn,
    ProfileItemOut,
    ProfileOut,
    SkillOut,
    SkillsIn,
    StoriesIn,
)
from landswell.core.auth import CurrentUser, CurrentUserDep
from landswell.core.db import SessionDep
from landswell.db import repositories
from landswell.profile import store
from landswell.profile.shapes import ItemKind, Story
from landswell.reading.skills import group_of

router = APIRouter(prefix="/profile", tags=["profile"], responses=ERROR_RESPONSES)


async def full_profile(session: SessionDep, user: CurrentUser) -> FullProfileOut:
    profile = await repositories.get_or_create_profile(session, user.id, user.email)
    await session.refresh(profile)
    parts = await store.read_parts(session, user.id)
    return FullProfileOut(
        **ProfileOut.model_validate(profile).model_dump(),
        items=[ProfileItemOut.model_validate(item) for item in parts.items],
        skills=[
            SkillOut(slug=skill.slug, name=skill.name, group=group_of(skill.name))
            for skill in parts.skills
        ],
        languages=[LanguageOut.model_validate(language) for language in parts.languages],
        own_sections=[OwnSectionOut.model_validate(own) for own in profile.own_sections],
        stories=[Story.model_validate(story) for story in profile.stories],
    )


@router.get("")
async def read_profile(user: CurrentUserDep, session: SessionDep) -> FullProfileOut:
    return await full_profile(session, user)


@router.put("/items/{kind}")
async def replace_items(
    kind: ItemKind, body: ItemsIn, user: CurrentUserDep, session: SessionDep
) -> FullProfileOut:
    """Save one list, such as all work experience, in the order given."""
    await repositories.get_or_create_profile(session, user.id, user.email)
    await store.replace_items(session, user.id, kind, body.items)
    await session.commit()
    return await full_profile(session, user)


@router.put("/skills")
async def replace_skills(
    body: SkillsIn, user: CurrentUserDep, session: SessionDep
) -> FullProfileOut:
    await repositories.get_or_create_profile(session, user.id, user.email)
    await store.replace_skills(session, user.id, body.skills)
    await session.commit()
    return await full_profile(session, user)


@router.put("/languages")
async def replace_languages(
    body: LanguagesIn, user: CurrentUserDep, session: SessionDep
) -> FullProfileOut:
    await repositories.get_or_create_profile(session, user.id, user.email)
    await store.replace_languages(session, user.id, body.languages)
    await session.commit()
    return await full_profile(session, user)


@router.put("/sections")
async def replace_own_sections(
    body: OwnSectionsIn, user: CurrentUserDep, session: SessionDep
) -> FullProfileOut:
    """What has a heading of their own, such as interests or references, in the order given."""
    await repositories.get_or_create_profile(session, user.id, user.email)
    await store.replace_own_sections(session, user.id, body.sections)
    await session.commit()
    return await full_profile(session, user)


@router.put("/stories")
async def replace_stories(
    body: StoriesIn, user: CurrentUserDep, session: SessionDep
) -> FullProfileOut:
    """What they've told about themselves that isn't for a CV, in the order given."""
    await repositories.get_or_create_profile(session, user.id, user.email)
    await store.replace_stories(session, user.id, body.stories)
    await session.commit()
    return await full_profile(session, user)
