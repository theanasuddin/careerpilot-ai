"""The daily round, emails, and next steps that someone puts off.

Revision ID: 0011
Revises: 0010
Create Date: 2026-12-23
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0011"
down_revision: str | None = "0010"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SCHEMA = "app"


def _now(name: str) -> sa.Column:
    return sa.Column(name, sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False)


def _yes_or_no(name: str, usual: str) -> sa.Column:
    return sa.Column(name, sa.Boolean(), server_default=sa.text(usual), nullable=False)


def _person(table: str, *, nullable: bool = False) -> tuple[sa.Column, sa.ForeignKeyConstraint]:
    return (
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=nullable),
        sa.ForeignKeyConstraint(
            ["user_id"],
            [f"{SCHEMA}.profiles.user_id"],
            name=f"fk_{table}_user_id_profiles",
            ondelete="CASCADE",
        ),
    )


def upgrade() -> None:
    op.add_column("profiles", sa.Column("last_seen_at", sa.DateTime(timezone=True)), schema=SCHEMA)
    op.add_column("agent_runs", _yes_or_no("scheduled", "false"), schema=SCHEMA)

    op.add_column("preferences", _yes_or_no("alerts_enabled", "true"), schema=SCHEMA)
    op.add_column(
        "preferences",
        sa.Column(
            "email_token",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        schema=SCHEMA,
    )
    op.create_unique_constraint(
        "uq_preferences_email_token", "preferences", ["email_token"], schema=SCHEMA
    )
    # Nobody could change this until now. 75 is a strong match, and there are too many of those
    # to send an email for each.
    op.alter_column("preferences", "alert_threshold", server_default=sa.text("85"), schema=SCHEMA)
    op.execute(f"update {SCHEMA}.preferences set alert_threshold = 85 where alert_threshold = 75")

    op.create_table(
        "scouted_jobs",
        *_person("scouted_jobs"),
        sa.Column("job_id", sa.BigInteger(), nullable=False),
        sa.Column("picked_at", sa.DateTime(timezone=True)),
        sa.Column("looks", sa.SmallInteger(), server_default=sa.text("1"), nullable=False),
        _now("created_at"),
        _now("updated_at"),
        sa.PrimaryKeyConstraint("user_id", "job_id", name="pk_scouted_jobs"),
        sa.ForeignKeyConstraint(
            ["job_id"],
            [f"{SCHEMA}.jobs.id"],
            name="fk_scouted_jobs_job_id_jobs",
            ondelete="CASCADE",
        ),
        schema=SCHEMA,
    )

    op.create_table(
        "emails",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        *_person("emails", nullable=True),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("key", sa.Text(), nullable=False),
        sa.Column("status", sa.Text(), server_default=sa.text("'ready'"), nullable=False),
        sa.Column("subject", sa.Text(), nullable=False),
        sa.Column("plain", sa.Text(), nullable=False),
        sa.Column("html", sa.Text(), nullable=False),
        sa.Column("error", sa.Text()),
        sa.Column("sent_at", sa.DateTime(timezone=True)),
        _now("created_at"),
        sa.PrimaryKeyConstraint("id", name="pk_emails"),
        sa.UniqueConstraint("key", name="uq_emails_key"),
        sa.CheckConstraint(
            "kind in ('daily', 'alert', 'owner')", name=op.f("ck_emails_kind_known")
        ),
        sa.CheckConstraint(
            "status in ('ready', 'sent', 'failed')", name=op.f("ck_emails_status_known")
        ),
        schema=SCHEMA,
    )
    op.create_index(
        "ix_emails_user_id", "emails", ["user_id", sa.text("created_at desc")], schema=SCHEMA
    )

    op.create_table(
        "put_off",
        *_person("put_off"),
        sa.Column("key", sa.Text(), nullable=False),
        sa.Column("until", sa.DateTime(timezone=True), nullable=False),
        _now("created_at"),
        sa.PrimaryKeyConstraint("user_id", "key", name="pk_put_off"),
        schema=SCHEMA,
    )

    for table in ("scouted_jobs", "emails", "put_off"):
        op.execute(f"alter table {SCHEMA}.{table} enable row level security")


def downgrade() -> None:
    for table in ("put_off", "emails", "scouted_jobs"):
        op.drop_table(table, schema=SCHEMA)
    op.alter_column("preferences", "alert_threshold", server_default=sa.text("75"), schema=SCHEMA)
    op.drop_constraint("uq_preferences_email_token", "preferences", schema=SCHEMA)
    op.drop_column("preferences", "email_token", schema=SCHEMA)
    op.drop_column("preferences", "alerts_enabled", schema=SCHEMA)
    op.drop_column("agent_runs", "scheduled", schema=SCHEMA)
    op.drop_column("profiles", "last_seen_at", schema=SCHEMA)
