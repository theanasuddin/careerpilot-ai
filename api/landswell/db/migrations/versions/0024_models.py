"""Models that people pick themselves, and their own accounts at OpenRouter.

Revision ID: 0024
Revises: 0023
Create Date: 2026-12-26
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB, UUID

revision: str = "0024"
down_revision: str | None = "0023"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SCHEMA = "app"


def upgrade() -> None:
    op.create_table(
        "model_accounts",
        sa.Column("user_id", UUID(as_uuid=True), nullable=False),
        sa.Column("sealed_key", sa.LargeBinary(), nullable=False),
        sa.Column("key_name", sa.Text(), nullable=False),
        sa.Column(
            "connected_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("user_id", name="pk_model_accounts"),
        sa.ForeignKeyConstraint(
            ["user_id"],
            [f"{SCHEMA}.profiles.user_id"],
            name="fk_model_accounts_user_id_profiles",
            ondelete="CASCADE",
        ),
        schema=SCHEMA,
    )
    op.execute(f"alter table {SCHEMA}.model_accounts enable row level security")
    op.add_column(
        "preferences",
        sa.Column("models", JSONB(), server_default=sa.text("'{}'::jsonb"), nullable=False),
        schema=SCHEMA,
    )


def downgrade() -> None:
    op.drop_column("preferences", "models", schema=SCHEMA)
    op.drop_table("model_accounts", schema=SCHEMA)
