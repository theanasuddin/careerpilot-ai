"""Runs of the agent with their steps, and the jobs people save.

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-22
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SCHEMA = "app"
TABLES = ("agent_runs", "agent_steps", "saved_jobs")


def _time(name: str, *, nullable: bool = False) -> sa.Column:
    return sa.Column(
        name,
        sa.DateTime(timezone=True),
        server_default=None if nullable else sa.func.now(),
        nullable=nullable,
    )


def _count(name: str) -> sa.Column:
    return sa.Column(name, sa.Integer(), server_default=sa.text("0"), nullable=False)


def _user_id(table: str) -> list[sa.schema.SchemaItem]:
    return [
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["user_id"],
            [f"{SCHEMA}.profiles.user_id"],
            name=f"fk_{table}_user_id_profiles",
            ondelete="CASCADE",
        ),
    ]


def upgrade() -> None:
    op.create_table(
        "agent_runs",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        *_user_id("agent_runs"),
        sa.Column("chat_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("goal", sa.Text(), nullable=False),
        sa.Column("status", sa.Text(), server_default=sa.text("'working'"), nullable=False),
        sa.Column("answer", postgresql.JSONB()),
        sa.Column("cut_short", sa.Text()),
        _time("retry_at", nullable=True),
        sa.Column("paused", postgresql.JSONB()),
        sa.Column("stop_asked", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column(
            "models", postgresql.ARRAY(sa.Text()), server_default=sa.text("'{}'"), nullable=False
        ),
        _count("input_tokens"),
        _count("cached_tokens"),
        _count("output_tokens"),
        _count("milliseconds"),
        _time("created_at"),
        _time("updated_at"),
        _time("finished_at", nullable=True),
        sa.PrimaryKeyConstraint("id", name="pk_agent_runs"),
        sa.CheckConstraint(
            "status in ('working', 'waiting', 'done', 'stopped', 'failed')",
            name=op.f("ck_agent_runs_status_known"),
        ),
        schema=SCHEMA,
    )
    op.create_index(
        "ix_agent_runs_user_id",
        "agent_runs",
        ["user_id", sa.text("created_at desc")],
        schema=SCHEMA,
    )
    op.create_index("ix_agent_runs_chat_id", "agent_runs", ["chat_id"], schema=SCHEMA)

    op.create_table(
        "agent_steps",
        sa.Column("run_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("position", sa.SmallInteger(), nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("why", sa.Text()),
        sa.Column("found", sa.Text()),
        sa.Column(
            "jobs",
            postgresql.ARRAY(sa.BigInteger()),
            server_default=sa.text("'{}'"),
            nullable=False,
        ),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("milliseconds", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("asked", postgresql.JSONB()),
        sa.Column("proposal", postgresql.JSONB()),
        sa.Column("call_id", sa.Text()),
        sa.Column("comment", sa.Text()),
        _time("created_at"),
        _time("updated_at"),
        sa.PrimaryKeyConstraint("run_id", "position", name="pk_agent_steps"),
        sa.ForeignKeyConstraint(
            ["run_id"],
            [f"{SCHEMA}.agent_runs.id"],
            name="fk_agent_steps_run_id_agent_runs",
            ondelete="CASCADE",
        ),
        sa.CheckConstraint(
            "status in ('working', 'waiting', 'approved', 'done', 'declined', 'failed')",
            name=op.f("ck_agent_steps_status_known"),
        ),
        schema=SCHEMA,
    )

    op.create_table(
        "saved_jobs",
        *_user_id("saved_jobs"),
        sa.Column("job_id", sa.BigInteger(), nullable=False),
        sa.Column("note", sa.Text()),
        sa.Column("run_id", postgresql.UUID(as_uuid=True)),
        _time("created_at"),
        sa.PrimaryKeyConstraint("user_id", "job_id", name="pk_saved_jobs"),
        sa.ForeignKeyConstraint(
            ["job_id"],
            [f"{SCHEMA}.jobs.id"],
            name="fk_saved_jobs_job_id_jobs",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["run_id"],
            [f"{SCHEMA}.agent_runs.id"],
            name="fk_saved_jobs_run_id_agent_runs",
            ondelete="SET NULL",
        ),
        schema=SCHEMA,
    )

    for table in TABLES:
        op.execute(f"alter table {SCHEMA}.{table} enable row level security")


def downgrade() -> None:
    for table in reversed(TABLES):
        op.drop_table(table, schema=SCHEMA)
