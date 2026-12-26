"""Tables. Everything lives in the `app` schema, which Supabase's public Data API doesn't
expose, so the browser's publishable key can't reach these tables directly."""

import uuid
from datetime import date, datetime, time
from typing import Any

from sqlalchemy import (
    ARRAY,
    REAL,
    BigInteger,
    Boolean,
    CheckConstraint,
    Computed,
    Date,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    Integer,
    LargeBinary,
    MetaData,
    SmallInteger,
    Text,
    Time,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, TSVECTOR, UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from landswell.db.vectors import HalfVector, Vector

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


def _json_list() -> Mapped[list[dict[str, Any]]]:
    return mapped_column(JSONB, server_default=text("'[]'::jsonb"), nullable=False)


def _yes() -> Mapped[bool]:
    return mapped_column(Boolean, server_default=text("true"), nullable=False)


def _no() -> Mapped[bool]:
    return mapped_column(Boolean, server_default=text("false"), nullable=False)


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
    # Only for letters and CVs. No model ever sees it.
    phone: Mapped[str | None] = mapped_column(Text)
    links: Mapped[list[str]] = _text_list()
    # Parts of a CV with a heading of their own: `landswell.profile.shapes.OwnSection`. No model
    # sees these either.
    own_sections: Mapped[list[dict[str, Any]]] = _json_list()
    # What they've told about themselves that isn't for a CV: `landswell.profile.shapes.Story`.
    stories: Mapped[list[dict[str, Any]]] = _json_list()
    # When they last had the app open, give or take an hour.
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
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
    # How much each part of the score counts, for the parts someone changed.
    weights: Mapped[dict[str, int]] = mapped_column(
        JSONB, server_default=text("'{}'::jsonb"), nullable=False
    )
    # What keeps a score low whatever else fits.
    limit_language: Mapped[bool] = _yes()
    limit_level: Mapped[bool] = _yes()
    limit_role: Mapped[bool] = _yes()
    limit_skills: Mapped[bool] = _yes()
    only_my_places: Mapped[bool] = _yes()
    # The daily email, and at what hour the round behind it begins.
    digest_enabled: Mapped[bool] = _yes()
    digest_hour: Mapped[int] = mapped_column(SmallInteger, server_default=text("7"), nullable=False)
    # An email during the day about a new job with this score or a better one.
    alerts_enabled: Mapped[bool] = _yes()
    alert_threshold: Mapped[int] = mapped_column(
        SmallInteger, server_default=text("85"), nullable=False
    )
    # One the evening before a saved job closes, one the evening before an interview, and one on
    # Fridays about the week.
    closing_enabled: Mapped[bool] = _yes()
    interview_enabled: Mapped[bool] = _yes()
    weekly_enabled: Mapped[bool] = _yes()
    timezone: Mapped[str] = mapped_column(
        Text, server_default=text("'Europe/Helsinki'"), nullable=False
    )
    # What their CV and letters look like: a `landswell.typeset.design.Choices`, without what
    # they left as it is.
    document_design: Mapped[dict[str, Any]] = mapped_column(
        JSONB, server_default=text("'{}'::jsonb"), nullable=False
    )
    # What the check of their CV found and they said is fine: the keys of
    # `landswell.cv.noticed.Notice`.
    cv_left_as_is: Mapped[list[str]] = _text_list()
    # How their letters and answers sound: a `landswell.voice.writing.WritingChoices`, without what
    # they left as it is.
    writing: Mapped[dict[str, Any]] = mapped_column(
        JSONB, server_default=text("'{}'::jsonb"), nullable=False
    )
    # Which models they picked themselves: a `landswell.llm.own.Chosen` for each kind of work that
    # they don't leave to us.
    models: Mapped[dict[str, Any]] = mapped_column(
        JSONB, server_default=text("'{}'::jsonb"), nullable=False
    )
    # Lets the link in an email switch emails off without signing in. It can't do more.
    email_token: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), server_default=text("gen_random_uuid()"), nullable=False, unique=True
    )
    created_at: Mapped[datetime] = _created_at()
    updated_at: Mapped[datetime] = _updated_at()


class WritingSample(Base):
    """Something they wrote themselves, to learn from how they write."""

    __tablename__ = "writing_samples"
    __table_args__ = (Index("ix_writing_samples_user_id", "user_id", "created_at"),)

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey(f"{SCHEMA}.profiles.user_id", ondelete="CASCADE"),
        nullable=False,
    )
    title: Mapped[str] = mapped_column(Text, nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = _created_at()


class ModelAccount(Base):
    """Someone's own account at OpenRouter, for models that they pay for themselves."""

    __tablename__ = "model_accounts"

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey(f"{SCHEMA}.profiles.user_id", ondelete="CASCADE"),
        primary_key=True,
    )
    # The key, which only our server can open: see `landswell.core.sealing`.
    sealed_key: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    # What OpenRouter calls the key on its page for it, the SHA-256 of the key.
    key_name: Mapped[str] = mapped_column(Text, nullable=False)
    connected_at: Mapped[datetime] = _created_at()


class Signature(Base):
    """What someone drew once, for the end of their letters. Apart from their preferences, which
    get read with nearly every request."""

    __tablename__ = "signatures"

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey(f"{SCHEMA}.profiles.user_id", ondelete="CASCADE"),
        primary_key=True,
    )
    # A `landswell.typeset.ink.Ink`.
    ink: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    created_at: Mapped[datetime] = _created_at()


class SavedSearch(Base):
    """Filters of the Jobs page that someone keeps under a name."""

    __tablename__ = "saved_searches"

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey(f"{SCHEMA}.profiles.user_id", ondelete="CASCADE"),
        nullable=False,
    )
    name: Mapped[str] = mapped_column(Text, nullable=False)
    # A `landswell.jobs.listing.Search`, without the filters that aren't set.
    filters: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    # When they last opened the new jobs in it. Whatever came after that is new.
    looked_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    created_at: Mapped[datetime] = _created_at()

    __table_args__ = (
        Index("uq_saved_searches_user_id_name", user_id, func.lower(name), unique=True),
    )


DOCUMENT_STATUSES = ("uploaded", "reading", "waiting", "ready", "failed")
ITEM_KINDS = (
    "experience",
    "education",
    "project",
    "certificate",
    "publication",
    "volunteering",
)
LANGUAGE_LEVELS = ("a1", "a2", "b1", "b2", "c1", "c2", "native")


ATTACHMENT_KINDS = (
    "work_certificate",
    "diploma",
    "transcript",
    "certificate",
    "language",
    "reference",
    "work_sample",
    "other",
)


def _in_list(column: str, values: tuple[str, ...]) -> str:
    quoted = ", ".join(f"'{value}'" for value in values)
    return f"{column} in ({quoted})"


def _owner() -> Mapped[uuid.UUID]:
    return mapped_column(
        UUID(as_uuid=True),
        ForeignKey(f"{SCHEMA}.profiles.user_id", ondelete="CASCADE"),
        nullable=False,
    )


class Document(Base):
    """An uploaded CV. The file itself is in Supabase Storage; this row has its text."""

    __tablename__ = "documents"
    __table_args__ = (
        UniqueConstraint("user_id", "sha256", name="uq_documents_user_id_sha256"),
        CheckConstraint("kind in ('cv')", name="kind_known"),
        CheckConstraint(_in_list("status", DOCUMENT_STATUSES), name="status_known"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    user_id: Mapped[uuid.UUID] = _owner()
    kind: Mapped[str] = mapped_column(Text, server_default=text("'cv'"), nullable=False)
    file_name: Mapped[str] = mapped_column(Text, nullable=False)
    mime_type: Mapped[str] = mapped_column(Text, nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    sha256: Mapped[str] = mapped_column(Text, nullable=False)
    storage_path: Mapped[str] = mapped_column(Text, nullable=False)
    pages: Mapped[int | None] = mapped_column(SmallInteger)
    plain_text: Mapped[str] = mapped_column(Text, nullable=False)
    # Links drawn on the page: {"text": "GitHub", "url": "https://..."}.
    links: Mapped[list[dict[str, Any]]] = _json_list()
    status: Mapped[str] = mapped_column(Text, server_default=text("'uploaded'"), nullable=False)
    error: Mapped[str | None] = mapped_column(Text)
    # What the model read, waiting for the person to check it.
    draft: Mapped[dict[str, Any] | None] = mapped_column(JSONB(none_as_null=True))
    read_by: Mapped[str | None] = mapped_column(Text)
    reading_since: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # While waiting for a free model: when we'll ask again.
    next_try_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    applied_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = _created_at()
    updated_at: Mapped[datetime] = _updated_at()


class Attachment(Base):
    """A certificate, a diploma, a reference or a sample of work that can go along with an
    application. The file itself is in Supabase Storage."""

    __tablename__ = "attachments"
    __table_args__ = (
        UniqueConstraint("user_id", "sha256", name="uq_attachments_user_id_sha256"),
        CheckConstraint(_in_list("kind", ATTACHMENT_KINDS), name="kind_known"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    user_id: Mapped[uuid.UUID] = _owner()
    kind: Mapped[str] = mapped_column(Text, nullable=False)
    # What it's about, such as the job or the course, and who gave it.
    title: Mapped[str | None] = mapped_column(Text)
    issuer: Mapped[str | None] = mapped_column(Text)
    # "2024", "2024-06" or "2024-06-14"
    issued_on: Mapped[str | None] = mapped_column(Text)
    language: Mapped[str | None] = mapped_column(Text)
    # Where anyone can check that it's real.
    link: Mapped[str | None] = mapped_column(Text)
    # What it was called when it came. It goes out under a name of ours.
    file_name: Mapped[str] = mapped_column(Text, nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    pages: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    sha256: Mapped[str] = mapped_column(Text, nullable=False)
    storage_path: Mapped[str] = mapped_column(Text, nullable=False)
    signed: Mapped[bool] = _no()
    # Whether its words were read from a picture. If they couldn't be, there are none.
    is_scan: Mapped[bool] = _no()
    # Without contact details, birth dates and identity codes
    plain_text: Mapped[str] = mapped_column(Text, server_default=text("''"), nullable=False)
    # Where identity codes and birth dates stand, and what goes out under a black bar. The bars
    # are drawn each time, so there's no second file, and only its size is kept.
    private: Mapped[list[dict[str, Any]]] = _json_list()
    covered: Mapped[list[dict[str, Any]]] = _json_list()
    covered_bytes: Mapped[int | None] = mapped_column(Integer)
    # The model that said what it is. Without one, our rules did.
    read_by: Mapped[str | None] = mapped_column(Text)
    # When the person said what it is.
    checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # What it says about them that they don't want on their profile.
    declined: Mapped[list[str]] = _text_list()
    created_at: Mapped[datetime] = _created_at()
    updated_at: Mapped[datetime] = _updated_at()


class ProfileItem(Base):
    """A job, a degree, a project or a certificate on someone's profile."""

    __tablename__ = "profile_items"
    __table_args__ = (
        CheckConstraint(_in_list("kind", ITEM_KINDS), name="kind_known"),
        Index("ix_profile_items_user_id", "user_id", "kind", "position"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    user_id: Mapped[uuid.UUID] = _owner()
    kind: Mapped[str] = mapped_column(Text, nullable=False)
    position: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    organization: Mapped[str | None] = mapped_column(Text)
    location: Mapped[str | None] = mapped_column(Text)
    # "2024" or "2024-06": CVs often give only the year.
    start_date: Mapped[str | None] = mapped_column(Text)
    end_date: Mapped[str | None] = mapped_column(Text)
    is_current: Mapped[bool] = _no()
    url: Mapped[str | None] = mapped_column(Text)
    highlights: Mapped[list[str]] = _text_list()
    # Whether it's on their CV. What isn't still counts for matches and letters.
    on_cv: Mapped[bool] = _yes()
    created_at: Mapped[datetime] = _created_at()
    updated_at: Mapped[datetime] = _updated_at()


class ProfileSkill(Base):
    __tablename__ = "profile_skills"

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey(f"{SCHEMA}.profiles.user_id", ondelete="CASCADE"),
        primary_key=True,
    )
    # From the skill catalog when we know the skill, so it can be matched with job ads.
    slug: Mapped[str] = mapped_column(Text, primary_key=True)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    position: Mapped[int] = mapped_column(SmallInteger, nullable=False)


class ProfileLanguage(Base):
    __tablename__ = "profile_languages"
    __table_args__ = (CheckConstraint(_in_list("level", LANGUAGE_LEVELS), name="level_known"),)

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey(f"{SCHEMA}.profiles.user_id", ondelete="CASCADE"),
        primary_key=True,
    )
    code: Mapped[str] = mapped_column(Text, primary_key=True)
    level: Mapped[str] = mapped_column(Text, nullable=False)
    position: Mapped[int] = mapped_column(SmallInteger, nullable=False)


# Job discovery. Companies and jobs are shared by everyone, except jobs that someone added:
# those carry `added_by` and only that person sees them.

ATS_KINDS = ("greenhouse", "lever", "ashby", "recruitee", "teamtailor")
WORK_MODES = ("onsite", "hybrid", "remote")
EMPLOYMENT_TYPES = ("full_time", "part_time", "contract", "internship", "thesis")
TASK_STATUSES = ("queued", "running", "done", "failed")
FINNISH_NEEDS = ("required", "likely", "plus", "not_required", "not_mentioned")
JOB_SENIORITIES = ("intern", "junior", "mid", "senior", "lead")

JOB_SEARCH_VECTOR = (
    "setweight(to_tsvector('english', coalesce(title, '')), 'A') || "
    "setweight(to_tsvector('english', coalesce(company_name, '')), 'B') || "
    "setweight(to_tsvector('english', coalesce(department, '')), 'C') || "
    "setweight(to_tsvector('english', coalesce(location_text, '')), 'C') || "
    "setweight(to_tsvector('english', left(coalesce(description_text, ''), 20000)), 'D')"
)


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
        Index("ix_jobs_added_by", "added_by", postgresql_where=text("added_by is not null")),
        CheckConstraint(
            "location_scope in ('europe', 'global', 'outside', 'unknown')",
            name="location_scope_known",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    # Pasted ads have no board to follow, so no company row.
    company_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey(f"{SCHEMA}.companies.id", ondelete="CASCADE")
    )
    added_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey(f"{SCHEMA}.profiles.user_id", ondelete="CASCADE")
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
    # What the person who added the job says about it: {"closes_on", "salary", "contacts"}. It
    # goes before what rules read in the ad, and a null means there's none.
    stated: Mapped[dict[str, Any] | None] = mapped_column(JSONB(none_as_null=True))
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
    # The version of the reading rules that last read the ad. 0 means it needs reading.
    reader_version: Mapped[int] = mapped_column(
        SmallInteger, server_default=text("0"), nullable=False
    )
    search_vector: Mapped[Any] = mapped_column(
        TSVECTOR, Computed(JOB_SEARCH_VECTOR, persisted=True), nullable=False
    )
    created_at: Mapped[datetime] = _created_at()
    updated_at: Mapped[datetime] = _updated_at()


class JobRequirements(Base):
    """What an ad asks for. Rules read every ad; a model adds English for the others."""

    __tablename__ = "job_requirements"
    __table_args__ = (
        CheckConstraint(_in_list("finnish", FINNISH_NEEDS), name="finnish_known"),
        CheckConstraint(
            f"seniority is null or {_in_list('seniority', JOB_SENIORITIES)}",
            name="seniority_known",
        ),
        Index("ix_job_requirements_finnish", "finnish"),
        Index("ix_job_requirements_must_skills", "must_skills", postgresql_using="gin"),
    )

    job_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey(f"{SCHEMA}.jobs.id", ondelete="CASCADE"), primary_key=True
    )
    # Hash of the title, the text and the version of the question to the model. The English
    # version stays while this does.
    source: Mapped[str] = mapped_column(Text, nullable=False)
    must: Mapped[list[dict[str, Any]]] = _json_list()
    nice: Mapped[list[dict[str, Any]]] = _json_list()
    languages: Mapped[list[dict[str, Any]]] = _json_list()
    conditions: Mapped[list[dict[str, Any]]] = _json_list()
    must_skills: Mapped[list[str]] = _text_list()
    nice_skills: Mapped[list[str]] = _text_list()
    mentioned_skills: Mapped[list[str]] = _text_list()
    finnish: Mapped[str] = mapped_column(Text, nullable=False)
    years: Mapped[int | None] = mapped_column(SmallInteger)
    seniority: Mapped[str | None] = mapped_column(Text)
    # The kinds of work the title names, from landswell.reading.roles.
    roles: Mapped[list[str]] = _text_list()
    # {"level", "required", "or_experience", "text"}, or null when the ad doesn't ask for one.
    degree: Mapped[dict[str, Any] | None] = mapped_column(JSONB(none_as_null=True))
    # The last day to apply and the sentence that says so, when the ad has one.
    closes_on: Mapped[date | None] = mapped_column(Date)
    closing_text: Mapped[str | None] = mapped_column(Text)
    # {"low", "high", "currency", "per", "text"}, when the ad says what the job pays.
    salary: Mapped[dict[str, Any] | None] = mapped_column(JSONB(none_as_null=True))
    # The people it names for questions: [{"name", "role", "email", "phone"}].
    contacts: Mapped[list[dict[str, Any]]] = _json_list()
    # For ads in other languages: {"title", "summary", "lines": {original: English}}.
    english: Mapped[dict[str, Any] | None] = mapped_column(JSONB(none_as_null=True))
    english_by: Mapped[str | None] = mapped_column(Text)
    english_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    read_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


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


# Matching. Everything here is about one person and one job, except the ads' vectors.

VERDICTS = ("good", "bad")
# What someone says about a job when rating it for the eval, best first.
RATINGS = ("strong", "possible", "none")


def _job(*, primary_key: bool = True) -> Mapped[int]:
    return mapped_column(
        BigInteger, ForeignKey(f"{SCHEMA}.jobs.id", ondelete="CASCADE"), primary_key=primary_key
    )


def _person() -> Mapped[uuid.UUID]:
    return mapped_column(
        UUID(as_uuid=True),
        ForeignKey(f"{SCHEMA}.profiles.user_id", ondelete="CASCADE"),
        primary_key=True,
    )


class JobVector(Base):
    """What an ad is about, as numbers from an embedding model. One row for each model, so two
    models can be compared."""

    __tablename__ = "job_vectors"

    job_id: Mapped[int] = _job()
    model: Mapped[str] = mapped_column(Text, primary_key=True)
    # Hash of the text that went to the model.
    source: Mapped[str] = mapped_column(Text, nullable=False)
    embedding: Mapped[Vector] = mapped_column(HalfVector(), nullable=False)
    made_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class MatchProfile(Base):
    """What a person's scores were computed from."""

    __tablename__ = "match_profiles"

    user_id: Mapped[uuid.UUID] = _person()
    # Hash of the profile, the preferences and the version of the scorer.
    source: Mapped[str] = mapped_column(Text, server_default=text("''"), nullable=False)
    # The profile as numbers, from the same model as the ads.
    model: Mapped[str | None] = mapped_column(Text)
    embedding: Mapped[Vector | None] = mapped_column(HalfVector())
    embedding_source: Mapped[str | None] = mapped_column(Text)
    embedded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Similarities only mean something next to each other: an ordinary ad and a very close one.
    low: Mapped[float | None] = mapped_column(REAL)
    high: Mapped[float | None] = mapped_column(REAL)
    # When the scheduler last checked that every score is up to date.
    checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Match(Base):
    """How well one job fits one person. It can always be computed again."""

    __tablename__ = "matches"
    __table_args__ = (Index("ix_matches_best", "user_id", text("score desc"), "job_id"),)

    user_id: Mapped[uuid.UUID] = _person()
    job_id: Mapped[int] = _job()
    score: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    # How well each part fits, 0 to 1: {"skills": 0.72, ...}.
    parts: Mapped[dict[str, float]] = mapped_column(JSONB, nullable=False)
    # The strictest limit on the score: "role", "language", "level", "skills" or nothing.
    limited_by: Mapped[str | None] = mapped_column(Text)
    in_my_places: Mapped[bool] = mapped_column(Boolean, nullable=False)
    similarity: Mapped[float | None] = mapped_column(REAL)
    # MatchProfile.source when this was computed.
    source: Mapped[str] = mapped_column(Text, nullable=False)
    made_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class MatchExplanation(Base):
    """A model's words on why a job fits. Every point names the lines it rests on."""

    __tablename__ = "match_explanations"

    user_id: Mapped[uuid.UUID] = _person()
    job_id: Mapped[int] = _job()
    # Hash of the lines the model saw. When they change, the words are out of date.
    source: Mapped[str] = mapped_column(Text, nullable=False)
    points: Mapped[list[dict[str, Any]]] = _json_list()
    made_by: Mapped[str] = mapped_column(Text, nullable=False)
    made_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class JobFeedback(Base):
    __tablename__ = "job_feedback"
    __table_args__ = (CheckConstraint(_in_list("verdict", VERDICTS), name="verdict_known"),)

    user_id: Mapped[uuid.UUID] = _person()
    job_id: Mapped[int] = _job()
    verdict: Mapped[str] = mapped_column(Text, nullable=False)
    reasons: Mapped[list[str]] = _text_list()
    created_at: Mapped[datetime] = _created_at()
    updated_at: Mapped[datetime] = _updated_at()


class JobRating(Base):
    """A job someone was asked to rate, to measure how often the scores agree with them."""

    __tablename__ = "job_ratings"
    __table_args__ = (
        CheckConstraint(f"rating is null or {_in_list('rating', RATINGS)}", name="rating_known"),
    )

    user_id: Mapped[uuid.UUID] = _person()
    job_id: Mapped[int] = _job()
    position: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    rating: Mapped[str | None] = mapped_column(Text)
    rated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = _created_at()


RUN_STATUSES = ("working", "waiting", "done", "stopped", "failed")
STEP_STATUSES = ("working", "waiting", "approved", "done", "declined", "failed")


def _count() -> Mapped[int]:
    return mapped_column(Integer, server_default=text("0"), nullable=False)


class AgentRun(Base):
    """A goal someone gave the agent, and what came of it."""

    __tablename__ = "agent_runs"
    __table_args__ = (
        CheckConstraint(_in_list("status", RUN_STATUSES), name="status_known"),
        Index("ix_agent_runs_user_id", "user_id", text("created_at desc")),
        Index("ix_agent_runs_chat_id", "chat_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    user_id: Mapped[uuid.UUID] = _owner()
    # A chat is a goal and the questions that followed it. It has the ID of its first run.
    chat_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    # The daily round, which the scheduler began.
    scheduled: Mapped[bool] = _no()
    goal: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(Text, server_default=text("'working'"), nullable=False)
    # {"text": ..., "jobs": [{"job_id", "text", "by_model"}]}
    answer: Mapped[dict[str, Any] | None] = mapped_column(JSONB(none_as_null=True))
    # Why the agent had to stop before it was done: "models_busy", "time".
    cut_short: Mapped[str | None] = mapped_column(Text)
    retry_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # What it takes to go on after the person's yes or no. It never leaves the server.
    paused: Mapped[dict[str, Any] | None] = mapped_column(JSONB(none_as_null=True))
    stop_asked: Mapped[bool] = _no()
    # "gpt-oss-120b on Groq"
    models: Mapped[list[str]] = _text_list()
    input_tokens: Mapped[int] = _count()
    cached_tokens: Mapped[int] = _count()
    output_tokens: Mapped[int] = _count()
    # Time at work, without the wait for the person.
    milliseconds: Mapped[int] = _count()
    created_at: Mapped[datetime] = _created_at()
    updated_at: Mapped[datetime] = _updated_at()
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class AgentStep(Base):
    """One thing the agent did, from landswell.agent.steps.Step."""

    __tablename__ = "agent_steps"
    __table_args__ = (CheckConstraint(_in_list("status", STEP_STATUSES), name="status_known"),)

    run_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey(f"{SCHEMA}.agent_runs.id", ondelete="CASCADE"),
        primary_key=True,
    )
    position: Mapped[int] = mapped_column(SmallInteger, primary_key=True)
    kind: Mapped[str] = mapped_column(Text, nullable=False)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    why: Mapped[str | None] = mapped_column(Text)
    found: Mapped[str | None] = mapped_column(Text)
    jobs: Mapped[list[int]] = mapped_column(
        ARRAY(BigInteger), server_default=text("'{}'"), nullable=False
    )
    status: Mapped[str] = mapped_column(Text, nullable=False)
    milliseconds: Mapped[int] = _count()
    # The question to a model that led to this step: the model, its tokens and its time.
    asked: Mapped[dict[str, Any] | None] = mapped_column(JSONB(none_as_null=True))
    proposal: Mapped[dict[str, Any] | None] = mapped_column(JSONB(none_as_null=True))
    call_id: Mapped[str | None] = mapped_column(Text)
    comment: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = _created_at()
    updated_at: Mapped[datetime] = _updated_at()


# Applications

STAGES = ("saved", "applied", "interview", "offer", "closed")
OUTCOMES = ("accepted", "rejected", "no_answer", "withdrawn")
EVENT_KINDS = ("stage", "note", "letter", "answer", "cv")
CV_STATUSES = ("writing", "ready")


class Application(Base):
    """A job on someone's list, from the day they save it to the last answer they get."""

    __tablename__ = "applications"
    __table_args__ = (
        UniqueConstraint("user_id", "job_id", name="uq_applications_user_id_job_id"),
        CheckConstraint(_in_list("stage", STAGES), name="stage_known"),
        CheckConstraint(
            f"outcome is null or {_in_list('outcome', OUTCOMES)}", name="outcome_known"
        ),
        CheckConstraint("(stage = 'closed') = (outcome is not null)", name="closed_with_outcome"),
        CheckConstraint("next_on is null or next_step is not null", name="next_step_named"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    user_id: Mapped[uuid.UUID] = _owner()
    job_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey(f"{SCHEMA}.jobs.id", ondelete="CASCADE"), nullable=False
    )
    stage: Mapped[str] = mapped_column(Text, server_default=text("'saved'"), nullable=False)
    # How it ended, once it's closed.
    outcome: Mapped[str | None] = mapped_column(Text)
    # Why the agent picked it, in its own words, and the run it did so in.
    reason: Mapped[str | None] = mapped_column(Text)
    run_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey(f"{SCHEMA}.agent_runs.id", ondelete="SET NULL")
    )
    applied_on: Mapped[date | None] = mapped_column(Date)
    next_step: Mapped[str | None] = mapped_column(Text)
    next_on: Mapped[date | None] = mapped_column(Date)
    # Whether there's anything in it that would be lost with it: a date, a note, a letter.
    started: Mapped[bool] = _no()
    # What goes along, in its order. None until they choose.
    pack: Mapped[dict[str, Any] | None] = mapped_column(JSONB(none_as_null=True))
    # When it came to this stage.
    moved_at: Mapped[datetime] = _created_at()
    created_at: Mapped[datetime] = _created_at()
    updated_at: Mapped[datetime] = _updated_at()


class ApplicationEvent(Base):
    """Something that happened to an application, and the notes someone took along the way."""

    __tablename__ = "application_events"
    __table_args__ = (
        CheckConstraint(_in_list("kind", EVENT_KINDS), name="kind_known"),
        Index("ix_application_events_application_id", "application_id", "at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    application_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey(f"{SCHEMA}.applications.id", ondelete="CASCADE"),
        nullable=False,
    )
    kind: Mapped[str] = mapped_column(Text, nullable=False)
    # Where it went, for a change of stage.
    stage: Mapped[str | None] = mapped_column(Text)
    outcome: Mapped[str | None] = mapped_column(Text)
    # What a note says.
    text: Mapped[str | None] = mapped_column(Text)
    by_agent: Mapped[bool] = _no()
    at: Mapped[datetime] = _created_at()
    edited_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ApplicationCv(Base):
    """What to change on someone's CV for one job, and what they said to each change. The CV
    itself is put together from their profile whenever someone looks at it."""

    __tablename__ = "application_cvs"
    __table_args__ = (CheckConstraint(_in_list("status", CV_STATUSES), name="status_known"),)

    application_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey(f"{SCHEMA}.applications.id", ondelete="CASCADE"),
        primary_key=True,
    )
    status: Mapped[str] = mapped_column(Text, server_default=text("'ready'"), nullable=False)
    # From landswell.cv.changes.Change.
    changes: Mapped[list[dict[str, Any]]] = _json_list()
    # How they were found, from landswell.core.steps.Step.
    steps: Mapped[list[dict[str, Any]]] = _json_list()
    made_by: Mapped[str | None] = mapped_column(Text)
    # Why nothing came from a model: "models_busy", "models_missing" or "broke_off".
    problem: Mapped[str | None] = mapped_column(Text)
    retry_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = _created_at()
    updated_at: Mapped[datetime] = _updated_at()


TEXT_KINDS = ("letter", "answer")
TEXT_STATUSES = ("writing", "draft", "approved", "failed")


class ApplicationText(Base):
    """A cover letter, or an answer to a question in an application form."""

    __tablename__ = "application_texts"
    __table_args__ = (
        CheckConstraint(_in_list("kind", TEXT_KINDS), name="kind_known"),
        CheckConstraint(_in_list("status", TEXT_STATUSES), name="status_known"),
        CheckConstraint("(kind = 'answer') = (question is not null)", name="answers_a_question"),
        Index("ix_application_texts_application_id", "application_id", "created_at"),
        Index(
            "uq_application_texts_letter",
            "application_id",
            unique=True,
            postgresql_where=text("kind = 'letter'"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    application_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey(f"{SCHEMA}.applications.id", ondelete="CASCADE"),
        nullable=False,
    )
    kind: Mapped[str] = mapped_column(Text, nullable=False)
    # What the form asks, and how long an answer it takes.
    question: Mapped[str | None] = mapped_column(Text)
    max_chars: Mapped[int | None] = mapped_column(Integer)
    # What the person said about this job, for the text to build on.
    own_words: Mapped[str | None] = mapped_column(Text)
    short: Mapped[bool] = _no()
    # How a model was to write it: a `landswell.voice.voice.VoiceName`, and for a letter a
    # `landswell.voice.tones.Opening`.
    tone: Mapped[str | None] = mapped_column(Text)
    opens: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text, server_default=text("'writing'"), nullable=False)
    # As it goes out, with the greeting and the name.
    body: Mapped[str] = mapped_column(Text, server_default=text("''"), nullable=False)
    # Sentences the person stands behind although a check found something in them.
    vouched: Mapped[list[str]] = _text_list()
    kept: Mapped[list[str]] = _text_list()
    # The lines a model wrote each sentence from: {sentence: {"ad": [...], "profile": [...]}}
    rests_on: Mapped[dict[str, Any]] = mapped_column(
        JSONB, server_default=text("'{}'::jsonb"), nullable=False
    )
    # How it was written, from landswell.core.steps.Step.
    steps: Mapped[list[dict[str, Any]]] = _json_list()
    # The version before this one, with the same names as the columns above.
    previous: Mapped[dict[str, Any] | None] = mapped_column(JSONB(none_as_null=True))
    # "gpt-oss-120b on Groq", or null when the person wrote it.
    made_by: Mapped[str | None] = mapped_column(Text)
    # What a model needs to hear from the person before it can write an answer.
    asks: Mapped[str | None] = mapped_column(Text)
    # Why there's nothing new: "models_busy", "models_missing" or "broke_off".
    problem: Mapped[str | None] = mapped_column(Text)
    retry_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = _created_at()
    updated_at: Mapped[datetime] = _updated_at()


# Interviews

INTERVIEW_KINDS = ("video", "phone", "on_site", "recorded", "task")
QUESTION_TOPICS = (
    "opening", "motive", "work", "skill", "story", "gap", "language", "practical", "for_them",
    "own",
)  # fmt: skip


def _of_application() -> Mapped[uuid.UUID]:
    return mapped_column(
        UUID(as_uuid=True),
        ForeignKey(f"{SCHEMA}.applications.id", ondelete="CASCADE"),
        nullable=False,
    )


class Interview(Base):
    """One of the talks someone is invited to: when it is, where, and who with."""

    __tablename__ = "interviews"
    __table_args__ = (
        CheckConstraint(f"kind is null or {_in_list('kind', INTERVIEW_KINDS)}", name="kind_known"),
        Index("ix_interviews_application_id", "application_id", "held_on"),
        Index("ix_interviews_held_on", "held_on"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    application_id: Mapped[uuid.UUID] = _of_application()
    # "Technical interview"
    name: Mapped[str] = mapped_column(Text, nullable=False)
    kind: Mapped[str | None] = mapped_column(Text)
    # On the person's own clock.
    held_on: Mapped[date] = mapped_column(Date, nullable=False)
    starts_at: Mapped[time | None] = mapped_column(Time)
    minutes: Mapped[int | None] = mapped_column(SmallInteger)
    # An address or a link.
    place: Mapped[str | None] = mapped_column(Text)
    # "Petra Salo, team lead". No model ever gets these.
    people: Mapped[list[str]] = _text_list()
    notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = _created_at()
    updated_at: Mapped[datetime] = _updated_at()


class InterviewPrep(Base):
    """How far someone's preparation is for the interviews of one application."""

    __tablename__ = "interview_preps"
    __table_args__ = (CheckConstraint(_in_list("status", CV_STATUSES), name="status_known"),)

    application_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey(f"{SCHEMA}.applications.id", ondelete="CASCADE"),
        primary_key=True,
    )
    status: Mapped[str] = mapped_column(Text, server_default=text("'ready'"), nullable=False)
    # What they want to get across, once they've changed what the rules chose.
    points: Mapped[list[str] | None] = mapped_column(ARRAY(Text))
    # The model that worded the questions, or null when the rules did.
    made_by: Mapped[str | None] = mapped_column(Text)
    # Why no model did: "models_busy", "models_missing" or "broke_off".
    problem: Mapped[str | None] = mapped_column(Text)
    retry_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = _created_at()
    updated_at: Mapped[datetime] = _updated_at()


class InterviewQuestion(Base):
    """Something that may come up in an interview, or that the person wants to ask there. What
    their profile has on it is looked up whenever someone looks."""

    __tablename__ = "interview_questions"
    __table_args__ = (
        CheckConstraint(_in_list("topic", QUESTION_TOPICS), name="topic_known"),
        Index("ix_interview_questions_application_id", "application_id", "position"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    application_id: Mapped[uuid.UUID] = _of_application()
    position: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    topic: Mapped[str] = mapped_column(Text, nullable=False)
    # What it's about, for the rules: the slug of a skill, or the name of a question they know.
    about: Mapped[str] = mapped_column(Text, server_default=text("''"), nullable=False)
    question: Mapped[str] = mapped_column(Text, nullable=False)
    # What they may ask after a good answer.
    then_ask: Mapped[str | None] = mapped_column(Text)
    # The line of the ad that brings it up: {"text": ..., "where": "Must have"}
    why: Mapped[dict[str, Any] | None] = mapped_column(JSONB(none_as_null=True))
    # What the person wants to say.
    notes: Mapped[str] = mapped_column(Text, server_default=text("''"), nullable=False)
    # Whether it's on the page for the day, whether they're done with it, and whether someone
    # really asked it.
    chosen: Mapped[bool] = _no()
    ready: Mapped[bool] = _no()
    asked: Mapped[bool] = _no()
    created_at: Mapped[datetime] = _created_at()
    updated_at: Mapped[datetime] = _updated_at()


class InterviewTry(Base):
    """An answer someone practised, typed or said out loud. Recordings aren't kept."""

    __tablename__ = "interview_tries"
    __table_args__ = (Index("ix_interview_tries_question_id", "question_id", "created_at"),)

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    question_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey(f"{SCHEMA}.interview_questions.id", ondelete="CASCADE"),
        nullable=False,
    )
    # The question itself, or the one that came after it.
    asked: Mapped[str] = mapped_column(Text, nullable=False)
    answer: Mapped[str] = mapped_column(Text, nullable=False)
    # How long they spoke. Null when they typed.
    seconds: Mapped[int | None] = mapped_column(SmallInteger)
    # From landswell.interviews.coach.Remarks, once a model has looked at it.
    remarks: Mapped[dict[str, Any] | None] = mapped_column(JSONB(none_as_null=True))
    made_by: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = _created_at()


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
    # Higher goes first. Someone waiting for their CV goes before the job boards.
    priority: Mapped[int] = mapped_column(SmallInteger, server_default=text("0"), nullable=False)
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


class ScoutedJob(Base):
    """A job that the daily round has looked at for someone, so it doesn't come up again
    every day."""

    __tablename__ = "scouted_jobs"

    user_id: Mapped[uuid.UUID] = _person()
    job_id: Mapped[int] = _job()
    # Null for one that others were better than.
    picked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    looks: Mapped[int] = mapped_column(SmallInteger, server_default=text("1"), nullable=False)
    created_at: Mapped[datetime] = _created_at()
    updated_at: Mapped[datetime] = _updated_at()


EMAIL_KINDS = ("welcome", "daily", "alert", "closing", "interview", "week", "owner", "message")
EMAIL_STATUSES = ("ready", "sent", "failed")


class Email(Base):
    """An email from us. It's stored before it's sent, so trying again sends the same one."""

    __tablename__ = "emails"
    __table_args__ = (
        CheckConstraint(_in_list("kind", EMAIL_KINDS), name="kind_known"),
        CheckConstraint(_in_list("status", EMAIL_STATUSES), name="status_known"),
        Index("ix_emails_user_id", "user_id", text("created_at desc")),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    # Who gets it, or who wrote it when it's a message to us. Null for a report on what fails.
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey(f"{SCHEMA}.profiles.user_id", ondelete="CASCADE")
    )
    kind: Mapped[str] = mapped_column(Text, nullable=False)
    # "daily:<user>:2026-12-23". There's only one email for each.
    key: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    status: Mapped[str] = mapped_column(Text, server_default=text("'ready'"), nullable=False)
    subject: Mapped[str] = mapped_column(Text, nullable=False)
    plain: Mapped[str] = mapped_column(Text, nullable=False)
    html: Mapped[str] = mapped_column(Text, nullable=False)
    error: Mapped[str | None] = mapped_column(Text)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = _created_at()


class PutOff(Base):
    """A next step that someone doesn't want to see for a while."""

    __tablename__ = "put_off"

    user_id: Mapped[uuid.UUID] = _person()
    # "follow_up:<application>"
    key: Mapped[str] = mapped_column(Text, primary_key=True)
    until: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = _created_at()


class ModelCall(Base):
    """One request to a model provider, for budgets and debugging. Never the text itself."""

    __tablename__ = "model_calls"
    __table_args__ = (Index("ix_model_calls_created_at", "created_at"),)

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey(f"{SCHEMA}.profiles.user_id", ondelete="SET NULL")
    )
    purpose: Mapped[str] = mapped_column(Text, nullable=False)
    provider: Mapped[str] = mapped_column(Text, nullable=False)
    model: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False)
    input_tokens: Mapped[int] = mapped_column(Integer, server_default=text("0"), nullable=False)
    output_tokens: Mapped[int] = mapped_column(Integer, server_default=text("0"), nullable=False)
    milliseconds: Mapped[int] = mapped_column(Integer, server_default=text("0"), nullable=False)
    error: Mapped[str | None] = mapped_column(Text)
    # Set when the provider says its free limit is used up: don't ask this model before then.
    retry_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = _created_at()


class DailyUsage(Base):
    """How often someone did something that has a daily limit, by UTC day."""

    __tablename__ = "daily_usage"

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey(f"{SCHEMA}.profiles.user_id", ondelete="CASCADE"),
        primary_key=True,
    )
    action: Mapped[str] = mapped_column(Text, primary_key=True)
    day: Mapped[date] = mapped_column(Date, primary_key=True)
    used: Mapped[int] = mapped_column(Integer, nullable=False)


class DemoVisitor(Base):
    """Someone who looks around the demo. The rest of what they have is a copy of the made-up
    person's, and goes with it a day later."""

    __tablename__ = "demo_visitors"

    user_id: Mapped[uuid.UUID] = _person()
    # They show this token with every request. We keep only its hash, like a password.
    token_hash: Mapped[str] = mapped_column(Text, unique=True, nullable=False)
    created_at: Mapped[datetime] = _created_at()


class DemoRun(Base):
    """A real run of the agent for the made-up person, to play back in the demo."""

    __tablename__ = "demo_runs"

    goal: Mapped[str] = mapped_column(Text, primary_key=True)
    # Every state that its steps went through, from landswell.demo.reel.Frame.
    frames: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, nullable=False)
    # The version of her story it was made with.
    story: Mapped[str] = mapped_column(Text, nullable=False)
    # What AgentRun has under the same names.
    answer: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    models: Mapped[list[str]] = _text_list()
    input_tokens: Mapped[int] = _count()
    cached_tokens: Mapped[int] = _count()
    output_tokens: Mapped[int] = _count()
    milliseconds: Mapped[int] = _count()
    made_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
