"""Applications with their history. Saved jobs become applications that haven't been sent.

`saved_jobs` stays for now, because the version of the API before this one still writes to it.

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-22
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0006"
down_revision: str | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SCHEMA = "app"
TABLES = ("applications", "application_events")


def _time(name: str, *, nullable: bool = False) -> sa.Column:
    return sa.Column(
        name,
        sa.DateTime(timezone=True),
        server_default=None if nullable else sa.func.now(),
        nullable=nullable,
    )


def _no(name: str) -> sa.Column:
    return sa.Column(name, sa.Boolean(), server_default=sa.text("false"), nullable=False)


def upgrade() -> None:
    op.create_table(
        "applications",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("job_id", sa.BigInteger(), nullable=False),
        sa.Column("stage", sa.Text(), server_default=sa.text("'saved'"), nullable=False),
        sa.Column("outcome", sa.Text()),
        sa.Column("reason", sa.Text()),
        sa.Column("run_id", postgresql.UUID(as_uuid=True)),
        sa.Column("applied_on", sa.Date()),
        sa.Column("next_step", sa.Text()),
        sa.Column("next_on", sa.Date()),
        _no("started"),
        _time("moved_at"),
        _time("created_at"),
        _time("updated_at"),
        sa.PrimaryKeyConstraint("id", name="pk_applications"),
        sa.UniqueConstraint("user_id", "job_id", name="uq_applications_user_id_job_id"),
        sa.ForeignKeyConstraint(
            ["user_id"],
            [f"{SCHEMA}.profiles.user_id"],
            name="fk_applications_user_id_profiles",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["job_id"],
            [f"{SCHEMA}.jobs.id"],
            name="fk_applications_job_id_jobs",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["run_id"],
            [f"{SCHEMA}.agent_runs.id"],
            name="fk_applications_run_id_agent_runs",
            ondelete="SET NULL",
        ),
        sa.CheckConstraint(
            "stage in ('saved', 'applied', 'interview', 'offer', 'closed')",
            name=op.f("ck_applications_stage_known"),
        ),
        sa.CheckConstraint(
            "outcome is null or outcome in ('accepted', 'rejected', 'no_answer', 'withdrawn')",
            name=op.f("ck_applications_outcome_known"),
        ),
        sa.CheckConstraint(
            "(stage = 'closed') = (outcome is not null)",
            name=op.f("ck_applications_closed_with_outcome"),
        ),
        sa.CheckConstraint(
            "next_on is null or next_step is not null",
            name=op.f("ck_applications_next_step_named"),
        ),
        schema=SCHEMA,
    )

    op.create_table(
        "application_events",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), nullable=False),
        sa.Column("application_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("stage", sa.Text()),
        sa.Column("outcome", sa.Text()),
        sa.Column("text", sa.Text()),
        _no("by_agent"),
        _time("at"),
        _time("edited_at", nullable=True),
        sa.PrimaryKeyConstraint("id", name="pk_application_events"),
        sa.ForeignKeyConstraint(
            ["application_id"],
            [f"{SCHEMA}.applications.id"],
            name="fk_application_events_application_id_applications",
            ondelete="CASCADE",
        ),
        sa.CheckConstraint(
            "kind in ('stage', 'note', 'letter', 'answer', 'cv')",
            name=op.f("ck_application_events_kind_known"),
        ),
        schema=SCHEMA,
    )
    op.create_index(
        "ix_application_events_application_id",
        "application_events",
        ["application_id", "at"],
        schema=SCHEMA,
    )

    for table in TABLES:
        op.execute(f"alter table {SCHEMA}.{table} enable row level security")

    op.execute(f"""
        insert into {SCHEMA}.applications
            (user_id, job_id, reason, run_id, moved_at, created_at, updated_at)
        select user_id, job_id, note, run_id, created_at, created_at, created_at
        from {SCHEMA}.saved_jobs
    """)
    op.execute(f"""
        insert into {SCHEMA}.application_events (application_id, kind, stage, by_agent, at)
        select id, 'stage', 'saved', run_id is not null, created_at
        from {SCHEMA}.applications
    """)


def downgrade() -> None:
    for table in reversed(TABLES):
        op.drop_table(table, schema=SCHEMA)
