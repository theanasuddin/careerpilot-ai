"""What we could find out about an ad. Whatever isn't certain stays empty, and is asked for."""

from dataclasses import dataclass, field, fields
from datetime import date
from typing import Literal, Self

from landswell.reading.people import Contact
from landswell.reading.salary import Salary
from landswell.sources.base import EmploymentType, WorkMode

Fact = Literal[
    "title", "company", "location", "work_mode", "employment_type", "closes_on", "salary"
]


@dataclass
class FoundAd:
    # The ad itself, cleaned.
    html: str = ""
    title: str | None = None
    company: str | None = None
    # As people write it: "Tampere, Finland".
    location: str | None = None
    work_mode: WorkMode | None = None
    employment_type: EmploymentType | None = None
    published_on: date | None = None
    closes_on: date | None = None
    # The ad's own words about that day.
    closing_text: str | None = None
    salary: Salary | None = None
    contacts: list[Contact] = field(default_factory=list)
    language: str | None = None

    def fill_from(self, other: Self) -> None:
        """Take what's missing here from another reading of the same ad."""
        for each in fields(self):
            if not getattr(self, each.name):
                setattr(self, each.name, getattr(other, each.name))


@dataclass(frozen=True)
class OtherJob:
    """A job that a page has a link to."""

    title: str
    url: str
