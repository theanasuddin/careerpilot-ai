"""The last day to apply for a job.

Revision ID: 0010
Revises: 0009
Create Date: 2026-12-23
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0010"
down_revision: str | None = "0009"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SCHEMA = "app"


def upgrade() -> None:
    op.add_column("job_requirements", sa.Column("closes_on", sa.Date()), schema=SCHEMA)
    op.add_column("job_requirements", sa.Column("closing_text", sa.Text()), schema=SCHEMA)


def downgrade() -> None:
    op.drop_column("job_requirements", "closing_text", schema=SCHEMA)
    op.drop_column("job_requirements", "closes_on", schema=SCHEMA)
