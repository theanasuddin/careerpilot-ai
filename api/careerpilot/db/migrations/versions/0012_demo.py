"""Visitors of the demo, and the agent's runs to play back in it.

Revision ID: 0012
Revises: 0011
Create Date: 2026-12-23
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0012"
down_revision: str | None = "0011"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SCHEMA = "app"


def _now(name: str) -> sa.Column:
    return sa.Column(name, sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False)


def _count(name: str) -> sa.Column:
    return sa.Column(name, sa.Integer(), server_default=sa.text("0"), nullable=False)


def upgrade() -> None:
    op.create_table(
        "demo_visitors",
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("token_hash", sa.Text(), nullable=False),
        _now("created_at"),
        sa.PrimaryKeyConstraint("user_id", name="pk_demo_visitors"),
        sa.UniqueConstraint("token_hash", name="uq_demo_visitors_token_hash"),
        sa.ForeignKeyConstraint(
            ["user_id"],
            [f"{SCHEMA}.profiles.user_id"],
            name="fk_demo_visitors_user_id_profiles",
            ondelete="CASCADE",
        ),
        schema=SCHEMA,
    )
    op.create_table(
        "demo_runs",
        sa.Column("goal", sa.Text(), nullable=False),
        sa.Column("frames", postgresql.JSONB(), nullable=False),
        sa.Column("answer", postgresql.JSONB(), nullable=False),
        sa.Column("story", sa.Text(), nullable=False),
        sa.Column(
            "models",
            postgresql.ARRAY(sa.Text()),
            server_default=sa.text("'{}'"),
            nullable=False,
        ),
        _count("input_tokens"),
        _count("cached_tokens"),
        _count("output_tokens"),
        _count("milliseconds"),
        _now("made_at"),
        sa.PrimaryKeyConstraint("goal", name="pk_demo_runs"),
        schema=SCHEMA,
    )
    for table in ("demo_visitors", "demo_runs"):
        op.execute(f"alter table {SCHEMA}.{table} enable row level security")


def downgrade() -> None:
    for table in ("demo_runs", "demo_visitors"):
        op.drop_table(table, schema=SCHEMA)
