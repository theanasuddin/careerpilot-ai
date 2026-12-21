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


class ProfileOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    email: str | None
    full_name: str | None
    headline: str | None
    city: str | None
    country: str | None
    summary: str | None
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


class CompanyRef(BaseModel):
    id: int
    slug: str
    name: str
    website: str | None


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


class JobOut(JobSummaryOut):
    department: str | None
    description_html: str
    url: str
    apply_url: str | None
    published_at: datetime | None
    first_seen_at: datetime
    last_seen_at: datetime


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
    open_jobs: int
    company_count: int
    last_refreshed_at: datetime | None


class JobImportIn(BaseModel):
    url: Annotated[str, StringConstraints(strip_whitespace=True, min_length=10, max_length=2000)]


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
