"""What someone keeps off their CV, and on their profile.

Revision ID: 0019
Revises: 0018
Create Date: 2026-12-25
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0019"
down_revision: str | None = "0018"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SCHEMA = "app"


def upgrade() -> None:
    op.add_column(
        "profile_items",
        sa.Column("on_cv", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        schema=SCHEMA,
    )


def downgrade() -> None:
    op.drop_column("profile_items", "on_cv", schema=SCHEMA)
