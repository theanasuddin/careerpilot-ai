"""The jobs, studies and projects of a CV, with their places on the profile page."""

from dataclasses import dataclass

from careerpilot.cv.changes import key_of
from careerpilot.db.models import ProfileItem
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
    items = [item for item in parts.items if item.kind == kind]
    return [Entry(item, place) for place, item in enumerate(items)]
