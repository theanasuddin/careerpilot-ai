"""What a job pays and who to ask about it, and what people say about the jobs they add.

Revision ID: 0021
Revises: 0020
Create Date: 2026-12-25
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision: str = "0021"
down_revision: str | None = "0020"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SCHEMA = "app"


def upgrade() -> None:
    op.add_column("jobs", sa.Column("stated", JSONB(), nullable=True), schema=SCHEMA)
    op.add_column("job_requirements", sa.Column("salary", JSONB(), nullable=True), schema=SCHEMA)
    op.add_column(
        "job_requirements",
        sa.Column("contacts", JSONB(), server_default=sa.text("'[]'::jsonb"), nullable=False),
        schema=SCHEMA,
    )


def downgrade() -> None:
    op.drop_column("job_requirements", "contacts", schema=SCHEMA)
    op.drop_column("job_requirements", "salary", schema=SCHEMA)
    op.drop_column("jobs", "stated", schema=SCHEMA)
