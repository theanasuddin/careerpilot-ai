"""Cover letters and answers, and a phone number to put on them.

`saved_jobs` stays once more, although nothing uses it now. It goes after a look at whether
every row of it is on the board.

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-22
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0007"
down_revision: str | None = "0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SCHEMA = "app"


def _time(name: str, *, nullable: bool = False) -> sa.Column:
    return sa.Column(
        name,
        sa.DateTime(timezone=True),
        server_default=None if nullable else sa.func.now(),
        nullable=nullable,
    )


def _texts(name: str) -> sa.Column:
    return sa.Column(
        name, postgresql.ARRAY(sa.Text()), server_default=sa.text("'{}'"), nullable=False
    )


def upgrade() -> None:
    op.create_table(
        "application_texts",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("application_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("question", sa.Text()),
        sa.Column("max_chars", sa.Integer()),
        sa.Column("own_words", sa.Text()),
        sa.Column("short", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("status", sa.Text(), server_default=sa.text("'writing'"), nullable=False),
        sa.Column("body", sa.Text(), server_default=sa.text("''"), nullable=False),
        _texts("vouched"),
        _texts("kept"),
        sa.Column(
            "rests_on", postgresql.JSONB(), server_default=sa.text("'{}'::jsonb"), nullable=False
        ),
        sa.Column(
            "steps", postgresql.JSONB(), server_default=sa.text("'[]'::jsonb"), nullable=False
        ),
        sa.Column("previous", postgresql.JSONB()),
        sa.Column("made_by", sa.Text()),
        sa.Column("problem", sa.Text()),
        _time("retry_at", nullable=True),
        _time("approved_at", nullable=True),
        _time("created_at"),
        _time("updated_at"),
        sa.PrimaryKeyConstraint("id", name="pk_application_texts"),
        sa.ForeignKeyConstraint(
            ["application_id"],
            [f"{SCHEMA}.applications.id"],
            name="fk_application_texts_application_id_applications",
            ondelete="CASCADE",
        ),
        sa.CheckConstraint(
            "kind in ('letter', 'answer')", name=op.f("ck_application_texts_kind_known")
        ),
        sa.CheckConstraint(
            "status in ('writing', 'draft', 'approved', 'failed')",
            name=op.f("ck_application_texts_status_known"),
        ),
        sa.CheckConstraint(
            "(kind = 'answer') = (question is not null)",
            name=op.f("ck_application_texts_answers_a_question"),
        ),
        schema=SCHEMA,
    )
    op.create_index(
        "ix_application_texts_application_id",
        "application_texts",
        ["application_id", "created_at"],
        schema=SCHEMA,
    )
    op.create_index(
        "uq_application_texts_letter",
        "application_texts",
        ["application_id"],
        unique=True,
        schema=SCHEMA,
        postgresql_where=sa.text("kind = 'letter'"),
    )
    op.execute(f"alter table {SCHEMA}.application_texts enable row level security")

    op.add_column("profiles", sa.Column("phone", sa.Text()), schema=SCHEMA)


def downgrade() -> None:
    op.drop_column("profiles", "phone", schema=SCHEMA)
    op.drop_table("application_texts", schema=SCHEMA)
