"""What a profile is made of. The API, the CV reader and later the agent share these."""

import re
from typing import Annotated, Literal, Self

from pydantic import AfterValidator, BaseModel, Field, StringConstraints, model_validator

from landswell.reading.language_names import LanguageCode
from landswell.reading.skills import skill_named, slugify, well_written

ItemKind = Literal[
    "experience", "education", "project", "certificate", "publication", "volunteering"
]
LanguageLevel = Literal["a1", "a2", "b1", "b2", "c1", "c2", "native"]
# What someone may tell about themselves beyond their CV. `landswell.letters.stories` has the words.
StoryTopic = Literal[
    "proud", "enjoys", "asked_for", "path", "next", "mistake", "conflict", "hard", "feedback",
    "leaving", "free_time", "other",
]  # fmt: skip

MAX_ITEMS = 40  # of one kind
MAX_HIGHLIGHTS = 25
MAX_HIGHLIGHT = 1000
MAX_SKILLS = 100
MAX_LANGUAGES = 20
MAX_LINKS = 10
MAX_OWN_SECTIONS = 8
MAX_OWN_LINES = 15
MAX_STORIES, MAX_STORY = 20, 1_500
# In bytes. We look jobs up by their address, and the database can't index much longer ones.
LONGEST_ADDRESS = 2_000


def _blank_to_none(value: str | None) -> str | None:
    return (value or "").strip() or None


def _web_address(value: str | None) -> str | None:
    """Accepts what people type, "github.com/me", and stores a link that works."""
    value = _blank_to_none(value)
    if value is None:
        return None
    if not re.match(r"[a-z][a-z0-9+.-]*:", value, re.IGNORECASE):
        value = f"https://{value}"
    if not re.fullmatch(r"https?://[^\s/.]+(?:\.[^\s/.]+)+(?:[/?#]\S*)?", value, re.IGNORECASE):
        raise ValueError("This doesn't look like a web address")
    return value


def _partial_date(value: str | None) -> str | None:
    value = _blank_to_none(value)
    if value is None:
        return None
    if not re.fullmatch(r"(?:19|20)\d\d(?:-(?:0[1-9]|1[0-2]))?", value):
        raise ValueError("Use a year or a year and month, such as 2024 or 2024-06")
    return value


def _fits_the_index(value: str | None) -> str | None:
    if value and len(value.encode()) > LONGEST_ADDRESS:
        raise ValueError("This web address is too long")
    return value


ShortText = Annotated[str | None, Field(max_length=200), AfterValidator(_blank_to_none)]
WebAddress = Annotated[str | None, Field(max_length=500), AfterValidator(_web_address)]
# Links to jobs are often long, because they say where the click came from.
JobAddress = Annotated[
    str | None,
    Field(max_length=4_000),
    AfterValidator(_web_address),
    AfterValidator(_fits_the_index),
]
# "2024" or "2024-06". CVs often give only the year.
PartialDate = Annotated[str | None, Field(max_length=7), AfterValidator(_partial_date)]
Highlight = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=MAX_HIGHLIGHT)
]
SkillName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]


class ProfileItemIn(BaseModel):
    """A job, a degree, a project, a certificate, a publication or a volunteer role."""

    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
    organization: ShortText = None
    location: ShortText = None
    start_date: PartialDate = None
    end_date: PartialDate = None
    is_current: bool = False
    url: WebAddress = None
    highlights: Annotated[list[Highlight], Field(max_length=MAX_HIGHLIGHTS)] = []
    # Whether it's on their CV. What isn't still counts for matches and letters.
    on_cv: bool = True

    @model_validator(mode="after")
    def _dates_in_order(self) -> Self:
        if self.is_current:
            self.end_date = None
        start, end = self.start_date, self.end_date
        # Compare only what both give: 2024 to 2024-06 is fine.
        if start and end and end[: len(start)] < start[: len(end)]:
            raise ValueError("The end date is before the start date")
        return self


class SpokenLanguage(BaseModel):
    code: LanguageCode
    level: LanguageLevel


class OwnSection(BaseModel):
    """A part of a CV under a heading of the person's own, such as interests or references. It may
    name other people, so no model ever sees it."""

    heading: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]
    lines: Annotated[list[Highlight], Field(min_length=1, max_length=MAX_OWN_LINES)]
    on_cv: bool = True


def _each_heading_once(sections: list[OwnSection]) -> list[OwnSection]:
    if len({section.heading.casefold() for section in sections}) < len(sections):
        raise ValueError("Two of these have the same heading")
    return sections


OwnSections = Annotated[
    list[OwnSection], Field(max_length=MAX_OWN_SECTIONS), AfterValidator(_each_heading_once)
]


class Story(BaseModel):
    """What they like about their work, what went wrong once: it's never on a CV, and letters,
    answers and interviews draw on it. Models read it."""

    topic: StoryTopic
    text: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=MAX_STORY)
    ]


def tidy_skills(names: list[str]) -> list[tuple[str, str]]:
    """Slug and name for each skill, once. "postgres" becomes PostgreSQL, and what's called
    either NLP or natural language processing stays the way the person says it."""
    result: dict[str, str] = {}
    for name in names:
        name = " ".join(name.split())
        parts = [part.strip() for part in name.split("/")]
        if len(parts) > 1 and not skill_named(name) and all(map(skill_named, parts)):
            result |= {slug: known for slug, known in tidy_skills(parts) if slug not in result}
            continue
        known = skill_named(name)
        if slug := known.slug if known else slugify(name):
            result.setdefault(slug, well_written(name))
    return list(result.items())
