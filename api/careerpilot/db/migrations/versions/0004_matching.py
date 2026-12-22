"""Scores for every person and job, embeddings, feedback and ratings.

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-22
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SCHEMA = "app"
TABLES = (
    "job_vectors",
    "match_profiles",
    "matches",
    "match_explanations",
    "job_feedback",
    "job_ratings",
)
SWITCHES = ("limit_language", "limit_level", "limit_role", "limit_skills", "only_my_places")


def _time(name: str, *, nullable: bool = False, now: bool = True) -> sa.Column:
    return sa.Column(
        name,
        sa.DateTime(timezone=True),
        server_default=sa.func.now() if now else None,
        nullable=nullable,
    )


def _text_list(name: str) -> sa.Column:
    return sa.Column(
        name, postgresql.ARRAY(sa.Text()), server_default=sa.text("'{}'"), nullable=False
    )


def _user_id(table: str) -> list[sa.schema.SchemaItem]:
    return [
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["user_id"],
            [f"{SCHEMA}.profiles.user_id"],
            name=f"fk_{table}_user_id_profiles",
            ondelete="CASCADE",
        ),
    ]


def _job_id(table: str) -> list[sa.schema.SchemaItem]:
    return [
        sa.Column("job_id", sa.BigInteger(), nullable=False),
        sa.ForeignKeyConstraint(
            ["job_id"], [f"{SCHEMA}.jobs.id"], name=f"fk_{table}_job_id_jobs", ondelete="CASCADE"
        ),
    ]


def upgrade() -> None:
    op.add_column("job_requirements", _text_list("roles"), schema=SCHEMA)
    op.add_column("job_requirements", sa.Column("degree", postgresql.JSONB()), schema=SCHEMA)

    op.add_column(
        "preferences",
        sa.Column(
            "weights", postgresql.JSONB(), server_default=sa.text("'{}'::jsonb"), nullable=False
        ),
        schema=SCHEMA,
    )
    for name in SWITCHES:
        op.add_column(
            "preferences",
            sa.Column(name, sa.Boolean(), server_default=sa.text("true"), nullable=False),
            schema=SCHEMA,
        )

    op.create_table(
        "job_vectors",
        *_job_id("job_vectors"),
        sa.Column("model", sa.Text(), nullable=False),
        sa.Column("source", sa.Text(), nullable=False),
        _time("made_at"),
        sa.PrimaryKeyConstraint("job_id", "model", name="pk_job_vectors"),
        schema=SCHEMA,
    )

    op.create_table(
        "match_profiles",
        *_user_id("match_profiles"),
        sa.Column("source", sa.Text(), server_default=sa.text("''"), nullable=False),
        sa.Column("model", sa.Text()),
        sa.Column("embedding_source", sa.Text()),
        _time("embedded_at", nullable=True, now=False),
        sa.Column("low", sa.REAL()),
        sa.Column("high", sa.REAL()),
        _time("checked_at", nullable=True, now=False),
        sa.PrimaryKeyConstraint("user_id", name="pk_match_profiles"),
        schema=SCHEMA,
    )

    op.create_table(
        "matches",
        *_user_id("matches"),
        *_job_id("matches"),
        sa.Column("score", sa.SmallInteger(), nullable=False),
        sa.Column("parts", postgresql.JSONB(), nullable=False),
        sa.Column("limited_by", sa.Text()),
        sa.Column("in_my_places", sa.Boolean(), nullable=False),
        sa.Column("similarity", sa.REAL()),
        sa.Column("source", sa.Text(), nullable=False),
        _time("made_at", now=False),
        sa.PrimaryKeyConstraint("user_id", "job_id", name="pk_matches"),
        schema=SCHEMA,
    )
    op.create_index(
        "ix_matches_best", "matches", ["user_id", sa.text("score desc"), "job_id"], schema=SCHEMA
    )

    op.create_table(
        "match_explanations",
        *_user_id("match_explanations"),
        *_job_id("match_explanations"),
        sa.Column("source", sa.Text(), nullable=False),
        sa.Column(
            "points", postgresql.JSONB(), server_default=sa.text("'[]'::jsonb"), nullable=False
        ),
        sa.Column("made_by", sa.Text(), nullable=False),
        _time("made_at"),
        sa.PrimaryKeyConstraint("user_id", "job_id", name="pk_match_explanations"),
        schema=SCHEMA,
    )

    op.create_table(
        "job_feedback",
        *_user_id("job_feedback"),
        *_job_id("job_feedback"),
        sa.Column("verdict", sa.Text(), nullable=False),
        _text_list("reasons"),
        _time("created_at"),
        _time("updated_at"),
        sa.PrimaryKeyConstraint("user_id", "job_id", name="pk_job_feedback"),
        sa.CheckConstraint(
            "verdict in ('good', 'bad')", name=op.f("ck_job_feedback_verdict_known")
        ),
        schema=SCHEMA,
    )

    op.create_table(
        "job_ratings",
        *_user_id("job_ratings"),
        *_job_id("job_ratings"),
        sa.Column("position", sa.SmallInteger(), nullable=False),
        sa.Column("rating", sa.Text()),
        _time("rated_at", nullable=True, now=False),
        _time("created_at"),
        sa.PrimaryKeyConstraint("user_id", "job_id", name="pk_job_ratings"),
        sa.CheckConstraint(
            "rating is null or rating in ('strong', 'possible', 'none')",
            name=op.f("ck_job_ratings_rating_known"),
        ),
        schema=SCHEMA,
    )

    # Supabase keeps extensions in a schema of their own. The columns have no fixed size, so
    # the model can change without a migration.
    op.execute(
        f"""
        do $$
        declare
          home text;
        begin
          if to_regnamespace('extensions') is not null then
            create extension if not exists vector with schema extensions;
          else
            create extension if not exists vector;
          end if;
          select n.nspname into strict home
          from pg_extension e join pg_namespace n on n.oid = e.extnamespace
          where e.extname = 'vector';
          execute format(
            'alter table {SCHEMA}.job_vectors add column embedding %I.halfvec not null', home
          );
          execute format(
            'alter table {SCHEMA}.match_profiles add column embedding %I.halfvec', home
          );
        end
        $$;
        """
    )

    for table in TABLES:
        op.execute(f"alter table {SCHEMA}.{table} enable row level security")


def downgrade() -> None:
    # The extension stays: something else may use it by now.
    for table in reversed(TABLES):
        op.drop_table(table, schema=SCHEMA)
    for name in ("weights", *SWITCHES):
        op.drop_column("preferences", name, schema=SCHEMA)
    op.drop_column("job_requirements", "degree", schema=SCHEMA)
    op.drop_column("job_requirements", "roles", schema=SCHEMA)
