"""The jobs, studies and projects of a CV: which ones are on it, and their places on the profile
page."""

import uuid
from copy import deepcopy
from dataclasses import dataclass

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from careerpilot.cv.changes import key_of, key_of_own
from careerpilot.cv.document import is_on_cv
from careerpilot.db.models import Profile, ProfileItem
from careerpilot.profile.shapes import ItemKind
from careerpilot.profile.store import ProfileParts


@dataclass(frozen=True)
class Entry:
    item: ProfileItem
    # Its place among those of its kind on the profile page.
    place: int

    @property
    def key(self) -> str:
        return key_of(self.item)

    @property
    def points(self) -> list[str]:
        return self.item.highlights

    @property
    def name(self) -> str:
        """ "Data engineer at Kuura" """
        where = self.item.organization if self.item.kind != "project" else None
        return f"{self.item.title} at {where}" if where else self.item.title

    def at(self, field: str) -> str:
        """The address of one of its fields on that page: "experience-2-points"."""
        return f"{self.item.kind}-{self.place}-{field}"


def entries(parts: ProfileParts, kind: ItemKind) -> list[Entry]:
    """Those that are on it."""
    items = [item for item in parts.items if item.kind == kind]
    return [Entry(item, place) for place, item in enumerate(items) if is_on_cv(item)]


async def put_on_cv(session: AsyncSession, user_id: uuid.UUID, key: str, *, on: bool) -> bool:
    """Have an entry or a section of their own on their CV, or keep it off. Whether there is one
    with that key. No score depends on it, so the profile is as old as it was. The caller
    commits."""
    items = await session.scalars(select(ProfileItem).where(ProfileItem.user_id == user_id))
    of_this_key = [item.id for item in items if key_of(item) == key]
    if of_this_key:
        await session.execute(
            update(ProfileItem).where(ProfileItem.id.in_(of_this_key)).values(on_cv=on)
        )
        return True
    profile = await session.get_one(Profile, user_id, with_for_update=True)
    sections = deepcopy(profile.own_sections)
    of_this_key = [own for own in sections if key_of_own(own["heading"]) == key]
    for own in of_this_key:
        own["on_cv"] = on
    if of_this_key:
        await session.execute(
            update(Profile)
            .where(Profile.user_id == user_id)
            .values(own_sections=sections, updated_at=Profile.updated_at)
        )
    return bool(of_this_key)
