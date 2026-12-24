"""Emails that carry a message from someone who uses the app.

Revision ID: 0014
Revises: 0013
Create Date: 2026-12-24
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0014"
down_revision: str | None = "0013"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SCHEMA = "app"
NAME = "ck_emails_kind_known"


def _allow(*kinds: str) -> None:
    op.drop_constraint(op.f(NAME), "emails", schema=SCHEMA, type_="check")
    listed = ", ".join(f"'{kind}'" for kind in kinds)
    op.create_check_constraint(op.f(NAME), "emails", f"kind in ({listed})", schema=SCHEMA)


def upgrade() -> None:
    _allow("daily", "alert", "owner", "message")


def downgrade() -> None:
    op.execute(f"delete from {SCHEMA}.emails where kind = 'message'")
    _allow("daily", "alert", "owner")
