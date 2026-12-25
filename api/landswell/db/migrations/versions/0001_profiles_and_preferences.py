"""Profiles and job preferences.

Revision ID: 0001
Revises:
Create Date: 2026-12-21
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SCHEMA = "app"
TEXT_LIST_DEFAULT = sa.text("'{}'")


def upgrade() -> None:
    op.execute(f"create schema if not exists {SCHEMA}")

    op.create_table(
        "profiles",
        sa.Column("user_id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("email", sa.Text()),
        sa.Column("full_name", sa.Text()),
        sa.Column("headline", sa.Text()),
        sa.Column("city", sa.Text()),
        sa.Column("country", sa.Text()),
        sa.Column("summary", sa.Text()),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.PrimaryKeyConstraint("user_id", name="pk_profiles"),
        schema=SCHEMA,
    )

    op.create_table(
        "preferences",
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "job_titles",
            postgresql.ARRAY(sa.Text()),
            server_default=TEXT_LIST_DEFAULT,
            nullable=False,
        ),
        sa.Column(
            "locations",
            postgresql.ARRAY(sa.Text()),
            server_default=TEXT_LIST_DEFAULT,
            nullable=False,
        ),
        sa.Column(
            "work_modes",
            postgresql.ARRAY(sa.Text()),
            server_default=TEXT_LIST_DEFAULT,
            nullable=False,
        ),
        sa.Column(
            "employment_types",
            postgresql.ARRAY(sa.Text()),
            server_default=TEXT_LIST_DEFAULT,
            nullable=False,
        ),
        sa.Column("seniority", sa.Text()),
        sa.Column(
            "excluded_companies",
            postgresql.ARRAY(sa.Text()),
            server_default=TEXT_LIST_DEFAULT,
            nullable=False,
        ),
        sa.Column(
            "alert_threshold", sa.SmallInteger(), server_default=sa.text("75"), nullable=False
        ),
        sa.Column("digest_enabled", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("digest_hour", sa.SmallInteger(), server_default=sa.text("7"), nullable=False),
        sa.Column(
            "timezone", sa.Text(), server_default=sa.text("'Europe/Helsinki'"), nullable=False
        ),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.PrimaryKeyConstraint("user_id", name="pk_preferences"),
        sa.ForeignKeyConstraint(
            ["user_id"],
            [f"{SCHEMA}.profiles.user_id"],
            name="fk_preferences_user_id_profiles",
            ondelete="CASCADE",
        ),
        sa.CheckConstraint(
            "alert_threshold between 0 and 100", name="ck_preferences_alert_threshold_range"
        ),
        sa.CheckConstraint("digest_hour between 0 and 23", name="ck_preferences_digest_hour_range"),
        schema=SCHEMA,
    )

    # Defence in depth. The `app` schema isn't exposed through Supabase's Data API, and the
    # API connects as the table owner. Row level security with owner-only policies means that
    # even if the schema were exposed by mistake, a user could only ever see their own rows.
    for table in ("profiles", "preferences"):
        op.execute(f"alter table {SCHEMA}.{table} enable row level security")
    op.execute(
        f"""
        do $$
        begin
          if to_regprocedure('auth.uid()') is not null
             and exists (select 1 from pg_roles where rolname = 'authenticated') then
            create policy profiles_owner on {SCHEMA}.profiles for all to authenticated
              using (user_id = auth.uid()) with check (user_id = auth.uid());
            create policy preferences_owner on {SCHEMA}.preferences for all to authenticated
              using (user_id = auth.uid()) with check (user_id = auth.uid());
          end if;
        end
        $$;
        """
    )


def downgrade() -> None:
    op.drop_table("preferences", schema=SCHEMA)
    op.drop_table("profiles", schema=SCHEMA)
