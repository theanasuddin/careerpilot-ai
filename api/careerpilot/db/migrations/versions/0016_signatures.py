"""The signature that someone drew for the end of their letters.

Revision ID: 0016
Revises: 0015
Create Date: 2026-12-24
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0016"
down_revision: str | None = "0015"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SCHEMA = "app"


def upgrade() -> None:
    op.create_table(
        "signatures",
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("ink", postgresql.JSONB(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.PrimaryKeyConstraint("user_id", name="pk_signatures"),
        sa.ForeignKeyConstraint(
            ["user_id"],
            [f"{SCHEMA}.profiles.user_id"],
            name="fk_signatures_user_id_profiles",
            ondelete="CASCADE",
        ),
        schema=SCHEMA,
    )
    op.execute(f"alter table {SCHEMA}.signatures enable row level security")


def downgrade() -> None:
    op.drop_table("signatures", schema=SCHEMA)
