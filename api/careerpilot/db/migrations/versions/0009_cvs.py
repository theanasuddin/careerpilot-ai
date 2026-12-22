"""What to change on a CV for one job.

Revision ID: 0009
Revises: 0008
Create Date: 2026-12-22
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0009"
down_revision: str | None = "0008"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SCHEMA = "app"


def _list(name: str) -> sa.Column:
    return sa.Column(
        name, postgresql.JSONB(), server_default=sa.text("'[]'::jsonb"), nullable=False
    )


def _now(name: str) -> sa.Column:
    return sa.Column(name, sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False)


def upgrade() -> None:
    op.create_table(
        "application_cvs",
        sa.Column("application_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("status", sa.Text(), server_default=sa.text("'ready'"), nullable=False),
        _list("changes"),
        _list("steps"),
        sa.Column("made_by", sa.Text()),
        sa.Column("problem", sa.Text()),
        sa.Column("retry_at", sa.DateTime(timezone=True)),
        _now("created_at"),
        _now("updated_at"),
        sa.PrimaryKeyConstraint("application_id", name="pk_application_cvs"),
        sa.ForeignKeyConstraint(
            ["application_id"],
            [f"{SCHEMA}.applications.id"],
            name="fk_application_cvs_application_id_applications",
            ondelete="CASCADE",
        ),
        sa.CheckConstraint(
            "status in ('writing', 'ready')", name=op.f("ck_application_cvs_status_known")
        ),
        schema=SCHEMA,
    )
    op.execute(f"alter table {SCHEMA}.application_cvs enable row level security")


def downgrade() -> None:
    op.drop_table("application_cvs", schema=SCHEMA)
