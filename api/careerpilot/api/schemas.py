"""Request and response shapes. The web app's TypeScript types are generated from these."""

import uuid
from datetime import datetime
from typing import Annotated, Literal
from zoneinfo import available_timezones

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
)

from careerpilot.documents.draft import Draft
from careerpilot.documents.extract import FileKind
from careerpilot.profile.shapes import (
    MAX_ITEMS,
    MAX_LANGUAGES,
    MAX_LINKS,
    MAX_SKILLS,
    ItemKind,
    LanguageLevel,
    ProfileItemIn,
    SkillName,
    SpokenLanguage,
    WebAddress,
)
from careerpilot.reading.language_names import LanguageCode

WorkMode = Literal["onsite", "hybrid", "remote"]
EmploymentType = Literal["full_time", "part_time", "contract", "internship", "thesis"]
Seniority = Literal["junior", "mid", "senior", "lead"]


def _blank_to_none(value: str | None) -> str | None:
    if value is None:
        return None
    value = value.strip()
    return value or None


Text80 = Annotated[str | None, Field(max_length=80), AfterValidator(_blank_to_none)]
Text120 = Annotated[str | None, Field(max_length=120), AfterValidator(_blank_to_none)]
Text160 = Annotated[str | None, Field(max_length=160), AfterValidator(_blank_to_none)]
Text2000 = Annotated[str | None, Field(max_length=2000), AfterValidator(_blank_to_none)]


ShortItem = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]


def _unique(items: list[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for item in items:
        key = item.casefold()
        if key not in seen:
            seen.add(key)
            result.append(item)
    return result


class ProfileIn(BaseModel):
    full_name: Text120 = None
    headline: Text160 = None
    city: Text80 = None
    country: Text80 = None
    summary: Text2000 = None
    links: Annotated[list[WebAddress], Field(max_length=MAX_LINKS)] = []

    @field_validator("links")
    @classmethod
    def _tidy_links(cls, items: list[str | None]) -> list[str | None]:
        return list(dict.fromkeys(item for item in items if item))


class ProfileOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    email: str | None
    full_name: str | None
    headline: str | None
    city: str | None
    country: str | None
    summary: str | None
    links: list[str]
    updated_at: datetime


class PreferencesIn(BaseModel):
    job_titles: Annotated[list[ShortItem], Field(max_length=20)] = []
    locations: Annotated[list[ShortItem], Field(max_length=20)] = []
    work_modes: list[WorkMode] = []
    employment_types: list[EmploymentType] = []
    seniority: Seniority | None = None
    excluded_companies: Annotated[list[ShortItem], Field(max_length=50)] = []
    alert_threshold: Annotated[int, Field(ge=50, le=100)] = 75
    digest_enabled: bool = True
    digest_hour: Annotated[int, Field(ge=0, le=23)] = 7
    timezone: str = "Europe/Helsinki"

    @field_validator("job_titles", "locations", "excluded_companies")
    @classmethod
    def _dedupe(cls, items: list[str]) -> list[str]:
        return _unique(items)

    @field_validator("work_modes", "employment_types")
    @classmethod
    def _dedupe_choices(cls, items: list[str]) -> list[str]:
        return list(dict.fromkeys(items))

    @field_validator("timezone")
    @classmethod
    def _known_timezone(cls, value: str) -> str:
        if value not in available_timezones():
            raise ValueError("Pick a time zone from the list")
        return value


class PreferencesOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    job_titles: list[str]
    locations: list[str]
    work_modes: list[WorkMode]
    employment_types: list[EmploymentType]
    seniority: Seniority | None
    excluded_companies: list[str]
    alert_threshold: int
    digest_enabled: bool
    digest_hour: int
    timezone: str
    updated_at: datetime


class MeOut(BaseModel):
    user_id: uuid.UUID
    email: str | None
    profile: ProfileOut
    preferences: PreferencesOut


class ProfileItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    kind: ItemKind
    title: str
    organization: str | None
    location: str | None
    start_date: str | None
    end_date: str | None
    is_current: bool
    url: str | None
    highlights: list[str]


class SkillOut(BaseModel):
    slug: str
    name: str
    # "Databases", "Cloud and DevOps". Null for a skill our catalog doesn't have.
    group: str | None


class LanguageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    code: LanguageCode
    level: LanguageLevel


class FullProfileOut(ProfileOut):
    items: list[ProfileItemOut]
    skills: list[SkillOut]
    languages: list[LanguageOut]


class ItemsIn(BaseModel):
    items: Annotated[list[ProfileItemIn], Field(max_length=MAX_ITEMS)]


class SkillsIn(BaseModel):
    skills: Annotated[list[SkillName], Field(max_length=MAX_SKILLS)]


class LanguagesIn(BaseModel):
    languages: Annotated[list[SpokenLanguage], Field(max_length=MAX_LANGUAGES)]


class KindedItemIn(ProfileItemIn):
    kind: ItemKind


class ReviewedCvIn(BaseModel):
    """What the person kept and corrected on the review page. Replaces the whole profile."""

    profile: ProfileIn
    items: Annotated[list[KindedItemIn], Field(max_length=MAX_ITEMS * 3)]
    skills: Annotated[list[SkillName], Field(max_length=MAX_SKILLS)]
    languages: Annotated[list[SpokenLanguage], Field(max_length=MAX_LANGUAGES)]


DocumentStatus = Literal["uploaded", "reading", "waiting", "ready", "failed"]


class DocumentOut(BaseModel):
    id: uuid.UUID
    file_name: str
    kind: FileKind
    size_bytes: int
    pages: int | None
    status: DocumentStatus
    # "gpt-oss-120b on Groq", or "rules" when no model was available.
    read_by: str | None
    read_at: datetime | None
    # While waiting for a free model: when it's tried again.
    next_try_at: datetime | None
    # When its draft became the profile.
    applied_at: datetime | None
    created_at: datetime


class DocumentDetailOut(DocumentOut):
    # The CV's text, line by line. The draft's items point at these lines.
    lines: list[str]
    draft: Draft | None


class DocumentListOut(BaseModel):
    items: list[DocumentOut]
    reads_left_today: int


class ReadIn(BaseModel):
    # "rules" skips the models and reads only what our own rules can.
    method: Literal["model", "rules"] = "model"


class DownloadOut(BaseModel):
    url: str


class FieldErrorOut(BaseModel):
    path: str
    message: str


class ErrorBody(BaseModel):
    code: str
    message: str
    fields: list[FieldErrorOut] | None = None


class ErrorOut(BaseModel):
    """Every error the API returns has this shape."""

    error: ErrorBody


ERROR_RESPONSES: dict[int | str, dict[str, object]] = {
    401: {"model": ErrorOut, "description": "Not signed in, or the session has ended"},
    422: {"model": ErrorOut, "description": "Some fields need fixing"},
}

LocationScope = Literal["europe", "global", "outside", "unknown"]


FinnishNeed = Literal["required", "likely", "plus", "not_required", "not_mentioned"]


class CompanyRef(BaseModel):
    # Null for an ad someone pasted in: it comes from no board we follow.
    id: int | None
    slug: str | None
    name: str
    website: str | None


class JobSkillOut(BaseModel):
    slug: str
    name: str
    # Whether it's on the person's profile, directly or through another skill: someone who
    # knows Next.js knows React.
    have: bool


class JobSummaryOut(BaseModel):
    id: int
    title: str
    company: CompanyRef
    location_text: str | None
    countries: list[str]
    cities: list[str]
    location_scope: LocationScope
    work_mode: WorkMode | None
    employment_type: EmploymentType | None
    language: str | None
    listed_at: datetime
    closed_at: datetime | None
    # An ad this person pasted in. Only they see it.
    pasted: bool
    # Null until the ad has been read, about a minute after it's found.
    finnish: FinnishNeed | None
    seniority: Literal["intern", "junior", "mid", "senior", "lead"] | None
    years: int | None
    # The first few skills the ad asks for.
    skills: list[JobSkillOut]


class RequirementLineOut(BaseModel):
    text: str
    # A model's translation, for ads in other languages. Null when there is none.
    english: str | None
    skills: list[JobSkillOut]
    # "Python, Go or similar": one of the skills is enough.
    any_of: bool


class LanguageNeedOut(BaseModel):
    # More than one means any of them will do.
    names: list[str]
    need: Literal["required", "plus", "not_required", "implied"]
    evidence: str
    your_level: LanguageLevel | None


class ConditionOut(BaseModel):
    kind: Literal["clearance", "citizenship", "right_to_work", "no_support", "support"]
    text: str


class RequirementsOut(BaseModel):
    must: list[RequirementLineOut]
    nice: list[RequirementLineOut]
    must_skills: list[JobSkillOut]
    nice_skills: list[JobSkillOut]
    mentioned_skills: list[JobSkillOut]
    languages: list[LanguageNeedOut]
    conditions: list[ConditionOut]


class EnglishVersionOut(BaseModel):
    """Written by a model, for ads in other languages."""

    title: str
    summary: str
    made_by: str


class JobOut(JobSummaryOut):
    department: str | None
    description_html: str
    url: str | None
    apply_url: str | None
    published_at: datetime | None
    first_seen_at: datetime
    last_seen_at: datetime
    requirements: RequirementsOut | None
    english: EnglishVersionOut | None
    # False while the profile has no skills, so "have" says nothing yet.
    compared: bool


class JobListOut(BaseModel):
    items: list[JobSummaryOut]
    total: int
    limit: int
    offset: int


class FacetOut(BaseModel):
    value: str
    label: str
    count: int


class JobFiltersOut(BaseModel):
    countries: list[FacetOut]
    companies: list[FacetOut]
    work_modes: list[FacetOut]
    employment_types: list[FacetOut]
    languages: list[FacetOut]
    finnish: list[FacetOut]
    open_jobs: int
    company_count: int
    last_refreshed_at: datetime | None


class JobImportIn(BaseModel):
    url: Annotated[str, StringConstraints(strip_whitespace=True, min_length=10, max_length=2000)]


def _single_line(value: str) -> str:
    return " ".join(value.split())


class JobPasteIn(BaseModel):
    title: Annotated[
        str, AfterValidator(_single_line), StringConstraints(min_length=2, max_length=200)
    ]
    company: Annotated[
        str, AfterValidator(_single_line), StringConstraints(min_length=1, max_length=120)
    ]
    location: Text120 = None
    url: WebAddress = None
    text: Annotated[str, StringConstraints(min_length=1, max_length=60_000)]
    # The same text with its formatting, when the browser had it. It keeps the lists.
    html: Annotated[str | None, Field(max_length=1_000_000)] = None


class CompanyOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    slug: str
    name: str
    website: str | None
    country: str | None
    ats: str
    on_watchlist: bool
    open_jobs: int
    last_success_at: datetime | None
    last_error: str | None


class HealthOut(BaseModel):
    status: Literal["ok"]
    version: str
    environment: str


class DatabaseHealthOut(BaseModel):
    status: Literal["ok"]
