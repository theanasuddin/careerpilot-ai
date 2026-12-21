"""Tables. Everything lives in the `app` schema, which Supabase's public Data API doesn't
expose, so the browser's publishable key can't reach these tables directly."""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    ARRAY,
    BigInteger,
    Boolean,
    CheckConstraint,
    Computed,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    Integer,
    MetaData,
    SmallInteger,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, TSVECTOR, UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

SCHEMA = "app"

NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    metadata = MetaData(schema=SCHEMA, naming_convention=NAMING_CONVENTION)


def _created_at() -> Mapped[datetime]:
    return mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


def _updated_at() -> Mapped[datetime]:
    return mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )


def _text_list() -> Mapped[list[str]]:
    return mapped_column(ARRAY(Text), server_default=text("'{}'"), nullable=False)


class Profile(Base):
    __tablename__ = "profiles"

    # Same ID as the Supabase Auth user.
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    email: Mapped[str | None] = mapped_column(Text)
    full_name: Mapped[str | None] = mapped_column(Text)
    headline: Mapped[str | None] = mapped_column(Text)
    city: Mapped[str | None] = mapped_column(Text)
    country: Mapped[str | None] = mapped_column(Text)
    summary: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = _created_at()
    updated_at: Mapped[datetime] = _updated_at()


class Preferences(Base):
    __tablename__ = "preferences"
    __table_args__ = (
        CheckConstraint("alert_threshold between 0 and 100", name="alert_threshold_range"),
        CheckConstraint("digest_hour between 0 and 23", name="digest_hour_range"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey(f"{SCHEMA}.profiles.user_id", ondelete="CASCADE"),
        primary_key=True,
    )
    job_titles: Mapped[list[str]] = _text_list()
    locations: Mapped[list[str]] = _text_list()
    work_modes: Mapped[list[str]] = _text_list()
    employment_types: Mapped[list[str]] = _text_list()
    seniority: Mapped[str | None] = mapped_column(Text)
    excluded_companies: Mapped[list[str]] = _text_list()
    alert_threshold: Mapped[int] = mapped_column(
        SmallInteger, server_default=text("75"), nullable=False
    )
    digest_enabled: Mapped[bool] = mapped_column(
        Boolean, server_default=text("true"), nullable=False
    )
    digest_hour: Mapped[int] = mapped_column(SmallInteger, server_default=text("7"), nullable=False)
    timezone: Mapped[str] = mapped_column(
        Text, server_default=text("'Europe/Helsinki'"), nullable=False
    )
    created_at: Mapped[datetime] = _created_at()
    updated_at: Mapped[datetime] = _updated_at()


# Job discovery. Companies and jobs are shared by everyone; nothing here belongs to one user.

ATS_KINDS = ("greenhouse", "lever", "ashby", "recruitee", "teamtailor")
WORK_MODES = ("onsite", "hybrid", "remote")
EMPLOYMENT_TYPES = ("full_time", "part_time", "contract", "internship", "thesis")
TASK_STATUSES = ("queued", "running", "done", "failed")

JOB_SEARCH_VECTOR = (
    "setweight(to_tsvector('english', coalesce(title, '')), 'A') || "
    "setweight(to_tsvector('english', coalesce(company_name, '')), 'B') || "
    "setweight(to_tsvector('english', coalesce(department, '')), 'C') || "
    "setweight(to_tsvector('english', coalesce(location_text, '')), 'C') || "
    "setweight(to_tsvector('english', left(coalesce(description_text, ''), 20000)), 'D')"
)


def _in_list(column: str, values: tuple[str, ...]) -> str:
    quoted = ", ".join(f"'{value}'" for value in values)
    return f"{column} in ({quoted})"


class Company(Base):
    """An employer and the public job board we read its openings from."""

    __tablename__ = "companies"
    __table_args__ = (
        UniqueConstraint("ats", "board_token", name="uq_companies_ats_board_token"),
        CheckConstraint(_in_list("ats", ATS_KINDS), name="ats_known"),
        CheckConstraint("region in ('us', 'eu')", name="region_known"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    slug: Mapped[str] = mapped_column(Text, unique=True, nullable=False)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    website: Mapped[str | None] = mapped_column(Text)
    country: Mapped[str | None] = mapped_column(Text)
    ats: Mapped[str] = mapped_column(Text, nullable=False)
    board_token: Mapped[str] = mapped_column(Text, nullable=False)
    # Greenhouse and Lever keep EU customers on separate hosts.
    region: Mapped[str] = mapped_column(Text, server_default=text("'us'"), nullable=False)
    on_watchlist: Mapped[bool] = mapped_column(
        Boolean, server_default=text("false"), nullable=False
    )
    fetch_interval_minutes: Mapped[int] = mapped_column(
        Integer, server_default=text("240"), nullable=False
    )
    next_fetch_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    last_fetched_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_success_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_error: Mapped[str | None] = mapped_column(Text)
    open_jobs: Mapped[int] = mapped_column(Integer, server_default=text("0"), nullable=False)
    created_at: Mapped[datetime] = _created_at()
    updated_at: Mapped[datetime] = _updated_at()


class Job(Base):
    """One opening, however many boards it was seen on."""

    __tablename__ = "jobs"
    __table_args__ = (
        CheckConstraint(
            f"work_mode is null or {_in_list('work_mode', WORK_MODES)}", name="work_mode_known"
        ),
        CheckConstraint(
            f"employment_type is null or {_in_list('employment_type', EMPLOYMENT_TYPES)}",
            name="employment_type_known",
        ),
        Index("ix_jobs_search_vector", "search_vector", postgresql_using="gin"),
        Index("ix_jobs_countries", "countries", postgresql_using="gin"),
        Index("ix_jobs_open_listed", "closed_at", text("listed_at desc"), "id"),
        Index("ix_jobs_company_id", "company_id"),
        Index("ix_jobs_canonical_url", "canonical_url"),
        CheckConstraint(
            "location_scope in ('europe', 'global', 'outside', 'unknown')",
            name="location_scope_known",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    company_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey(f"{SCHEMA}.companies.id", ondelete="CASCADE"), nullable=False
    )
    company_name: Mapped[str] = mapped_column(Text, nullable=False)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    department: Mapped[str | None] = mapped_column(Text)
    location_text: Mapped[str | None] = mapped_column(Text)
    countries: Mapped[list[str]] = _text_list()
    cities: Mapped[list[str]] = _text_list()
    # "europe" when an office or a remote area is in Europe, "global" for remote jobs open
    # anywhere, "unknown" when we couldn't place it. Jobs only outside Europe are skipped,
    # unless someone imports one by its link ("outside").
    location_scope: Mapped[str] = mapped_column(
        Text, server_default=text("'unknown'"), nullable=False
    )
    work_mode: Mapped[str | None] = mapped_column(Text)
    employment_type: Mapped[str | None] = mapped_column(Text)
    description_html: Mapped[str] = mapped_column(Text, server_default=text("''"), nullable=False)
    description_text: Mapped[str] = mapped_column(Text, server_default=text("''"), nullable=False)
    language: Mapped[str | None] = mapped_column(Text)
    url: Mapped[str] = mapped_column(Text, nullable=False)
    apply_url: Mapped[str | None] = mapped_column(Text)
    canonical_url: Mapped[str] = mapped_column(Text, nullable=False)
    fingerprint: Mapped[str] = mapped_column(Text, unique=True, nullable=False)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # When the job first appeared, by the board's date if it has one. Lists sort by this.
    listed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    first_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    last_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    search_vector: Mapped[Any] = mapped_column(
        TSVECTOR, Computed(JOB_SEARCH_VECTOR, persisted=True), nullable=False
    )
    created_at: Mapped[datetime] = _created_at()
    updated_at: Mapped[datetime] = _updated_at()


class JobPosting(Base):
    """A sighting of a job on one board, keyed by that board's own ID."""

    __tablename__ = "job_postings"
    __table_args__ = (
        UniqueConstraint("source", "external_id", name="uq_job_postings_source_external_id"),
        Index("ix_job_postings_job_id", "job_id"),
        Index("ix_job_postings_company_open", "company_id", "closed_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    job_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey(f"{SCHEMA}.jobs.id", ondelete="CASCADE"), nullable=False
    )
    company_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey(f"{SCHEMA}.companies.id", ondelete="CASCADE"), nullable=False
    )
    source: Mapped[str] = mapped_column(Text, nullable=False)
    external_id: Mapped[str] = mapped_column(Text, nullable=False)
    url: Mapped[str] = mapped_column(Text, nullable=False)
    content_hash: Mapped[str] = mapped_column(Text, nullable=False)
    raw: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    first_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    last_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Task(Base):
    """Background work, picked up by the tick endpoint that Supabase Cron calls every minute."""

    __tablename__ = "tasks"
    __table_args__ = (
        CheckConstraint(_in_list("status", TASK_STATUSES), name="status_known"),
        Index("ix_tasks_due", "status", "run_after"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    kind: Mapped[str] = mapped_column(Text, nullable=False)
    payload: Mapped[dict[str, Any]] = mapped_column(
        JSONB, server_default=text("'{}'::jsonb"), nullable=False
    )
    status: Mapped[str] = mapped_column(Text, server_default=text("'queued'"), nullable=False)
    attempts: Mapped[int] = mapped_column(Integer, server_default=text("0"), nullable=False)
    max_attempts: Mapped[int] = mapped_column(Integer, server_default=text("4"), nullable=False)
    run_after: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    leased_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    idempotency_key: Mapped[str] = mapped_column(Text, unique=True, nullable=False)
    last_error: Mapped[str | None] = mapped_column(Text)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = _created_at()
    updated_at: Mapped[datetime] = _updated_at()


class InternalSetting(Base):
    """Values the database and the API share, such as the secret that Supabase Cron sends."""

    __tablename__ = "internal_settings"

    key: Mapped[str] = mapped_column(Text, primary_key=True)
    value: Mapped[str] = mapped_column(Text, nullable=False)
    updated_at: Mapped[datetime] = _updated_at()
