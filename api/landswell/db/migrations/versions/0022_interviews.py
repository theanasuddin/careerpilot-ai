"""Interviews: when and where they are, what may come up, and the answers people practise.

Revision ID: 0022
Revises: 0021
Create Date: 2026-12-26
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID

revision: str = "0022"
down_revision: str | None = "0021"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SCHEMA = "app"
TABLES = ("interviews", "interview_preps", "interview_questions", "interview_tries")
KIND = "ck_emails_kind_known"


def _allow(*kinds: str) -> None:
    op.drop_constraint(op.f(KIND), "emails", schema=SCHEMA, type_="check")
    listed = ", ".join(f"'{kind}'" for kind in kinds)
    op.create_check_constraint(op.f(KIND), "emails", f"kind in ({listed})", schema=SCHEMA)


def _id() -> sa.Column:
    return sa.Column(
        "id", UUID(as_uuid=True), server_default=sa.text("gen_random_uuid()"), nullable=False
    )


def _time(name: str, *, nullable: bool = False) -> sa.Column:
    return sa.Column(
        name,
        sa.DateTime(timezone=True),
        server_default=None if nullable else sa.func.now(),
        nullable=nullable,
    )


def _no(name: str) -> sa.Column:
    return sa.Column(name, sa.Boolean(), server_default=sa.text("false"), nullable=False)


def _belongs_to(table: str, column: str, parent: str) -> sa.ForeignKeyConstraint:
    return sa.ForeignKeyConstraint(
        [column],
        [f"{SCHEMA}.{parent}.id"],
        name=f"fk_{table}_{column}_{parent}",
        ondelete="CASCADE",
    )


def upgrade() -> None:
    op.create_table(
        "interviews",
        _id(),
        sa.Column("application_id", UUID(as_uuid=True), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("kind", sa.Text()),
        sa.Column("held_on", sa.Date(), nullable=False),
        sa.Column("starts_at", sa.Time()),
        sa.Column("minutes", sa.SmallInteger()),
        sa.Column("place", sa.Text()),
        sa.Column("people", ARRAY(sa.Text()), server_default=sa.text("'{}'"), nullable=False),
        sa.Column("notes", sa.Text()),
        _time("created_at"),
        _time("updated_at"),
        sa.PrimaryKeyConstraint("id", name="pk_interviews"),
        _belongs_to("interviews", "application_id", "applications"),
        sa.CheckConstraint(
            "kind is null or kind in ('video', 'phone', 'on_site', 'recorded', 'task')",
            name=op.f("ck_interviews_kind_known"),
        ),
        schema=SCHEMA,
    )
    op.create_index(
        "ix_interviews_application_id", "interviews", ["application_id", "held_on"], schema=SCHEMA
    )
    op.create_index("ix_interviews_held_on", "interviews", ["held_on"], schema=SCHEMA)

    op.create_table(
        "interview_preps",
        sa.Column("application_id", UUID(as_uuid=True), nullable=False),
        sa.Column("status", sa.Text(), server_default=sa.text("'ready'"), nullable=False),
        sa.Column("points", ARRAY(sa.Text())),
        sa.Column("made_by", sa.Text()),
        sa.Column("problem", sa.Text()),
        _time("retry_at", nullable=True),
        _time("created_at"),
        _time("updated_at"),
        sa.PrimaryKeyConstraint("application_id", name="pk_interview_preps"),
        _belongs_to("interview_preps", "application_id", "applications"),
        sa.CheckConstraint(
            "status in ('writing', 'ready')", name=op.f("ck_interview_preps_status_known")
        ),
        schema=SCHEMA,
    )

    op.create_table(
        "interview_questions",
        _id(),
        sa.Column("application_id", UUID(as_uuid=True), nullable=False),
        sa.Column("position", sa.SmallInteger(), nullable=False),
        sa.Column("topic", sa.Text(), nullable=False),
        sa.Column("about", sa.Text(), server_default=sa.text("''"), nullable=False),
        sa.Column("question", sa.Text(), nullable=False),
        sa.Column("then_ask", sa.Text()),
        sa.Column("why", JSONB()),
        sa.Column("notes", sa.Text(), server_default=sa.text("''"), nullable=False),
        _no("chosen"),
        _no("ready"),
        _no("asked"),
        _time("created_at"),
        _time("updated_at"),
        sa.PrimaryKeyConstraint("id", name="pk_interview_questions"),
        _belongs_to("interview_questions", "application_id", "applications"),
        sa.CheckConstraint(
            "topic in ('opening', 'motive', 'work', 'skill', 'story', 'gap', 'language', "
            "'practical', 'for_them', 'own')",
            name=op.f("ck_interview_questions_topic_known"),
        ),
        schema=SCHEMA,
    )
    op.create_index(
        "ix_interview_questions_application_id",
        "interview_questions",
        ["application_id", "position"],
        schema=SCHEMA,
    )

    op.create_table(
        "interview_tries",
        _id(),
        sa.Column("question_id", UUID(as_uuid=True), nullable=False),
        sa.Column("asked", sa.Text(), nullable=False),
        sa.Column("answer", sa.Text(), nullable=False),
        sa.Column("seconds", sa.SmallInteger()),
        sa.Column("remarks", JSONB()),
        sa.Column("made_by", sa.Text()),
        _time("created_at"),
        sa.PrimaryKeyConstraint("id", name="pk_interview_tries"),
        _belongs_to("interview_tries", "question_id", "interview_questions"),
        schema=SCHEMA,
    )
    op.create_index(
        "ix_interview_tries_question_id",
        "interview_tries",
        ["question_id", "created_at"],
        schema=SCHEMA,
    )

    for table in TABLES:
        op.execute(f"alter table {SCHEMA}.{table} enable row level security")

    op.add_column(
        "preferences",
        sa.Column(
            "interview_enabled", sa.Boolean(), server_default=sa.text("true"), nullable=False
        ),
        schema=SCHEMA,
    )
    _allow("welcome", "daily", "alert", "closing", "interview", "week", "owner", "message")


def downgrade() -> None:
    op.execute(f"delete from {SCHEMA}.emails where kind = 'interview'")
    _allow("welcome", "daily", "alert", "closing", "week", "owner", "message")
    op.drop_column("preferences", "interview_enabled", schema=SCHEMA)
    for table in reversed(TABLES):
        op.drop_table(table, schema=SCHEMA)
