"""What a model needs to hear before it can answer a question in a form.

Revision ID: 0008
Revises: 0007
Create Date: 2026-12-22
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0008"
down_revision: str | None = "0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SCHEMA = "app"


def upgrade() -> None:
    op.add_column("application_texts", sa.Column("asks", sa.Text()), schema=SCHEMA)


def downgrade() -> None:
    op.drop_column("application_texts", "asks", schema=SCHEMA)
