"""Tables. Everything lives in the `app` schema, which Supabase's public Data API doesn't
expose, so the browser's publishable key can't reach these tables directly."""

import uuid
from datetime import datetime

from sqlalchemy import (
    ARRAY,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    MetaData,
    SmallInteger,
    Text,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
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
