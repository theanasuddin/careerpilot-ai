"""How someone writes: texts of their own, the tone of each letter, and what it begins with.

Revision ID: 0023
Revises: 0022
Create Date: 2026-12-26
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB, UUID

revision: str = "0023"
down_revision: str | None = "0022"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SCHEMA = "app"


def upgrade() -> None:
    op.create_table(
        "writing_samples",
        sa.Column(
            "id", UUID(as_uuid=True), server_default=sa.text("gen_random_uuid()"), nullable=False
        ),
        sa.Column("user_id", UUID(as_uuid=True), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name="pk_writing_samples"),
        sa.ForeignKeyConstraint(
            ["user_id"],
            [f"{SCHEMA}.profiles.user_id"],
            name="fk_writing_samples_user_id_profiles",
            ondelete="CASCADE",
        ),
        schema=SCHEMA,
    )
    op.create_index(
        "ix_writing_samples_user_id", "writing_samples", ["user_id", "created_at"], schema=SCHEMA
    )
    op.execute(f"alter table {SCHEMA}.writing_samples enable row level security")

    op.add_column(
        "preferences",
        sa.Column("writing", JSONB(), server_default=sa.text("'{}'::jsonb"), nullable=False),
        schema=SCHEMA,
    )
    for name in ("tone", "opens"):
        op.add_column("application_texts", sa.Column(name, sa.Text()), schema=SCHEMA)


def downgrade() -> None:
    for name in ("opens", "tone"):
        op.drop_column("application_texts", name, schema=SCHEMA)
    op.drop_column("preferences", "writing", schema=SCHEMA)
    op.drop_table("writing_samples", schema=SCHEMA)
