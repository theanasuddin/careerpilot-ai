"""CVs, the structured profile, what each job asks for, and a log of model calls.

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-22
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SCHEMA = "app"
TABLES = (
    "documents",
    "profile_items",
    "profile_skills",
    "profile_languages",
    "job_requirements",
    "model_calls",
    "daily_usage",
)


def _timestamps() -> list[sa.Column]:
    return [
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
    ]


def _text_list(name: str) -> sa.Column:
    return sa.Column(
        name, postgresql.ARRAY(sa.Text()), server_default=sa.text("'{}'"), nullable=False
    )


def _json(name: str, default: str) -> sa.Column:
    return sa.Column(
        name, postgresql.JSONB(), server_default=sa.text(f"'{default}'::jsonb"), nullable=False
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


def upgrade() -> None:
    op.add_column("profiles", _text_list("links"), schema=SCHEMA)

    op.create_table(
        "documents",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        *_user_id("documents"),
        sa.Column("kind", sa.Text(), server_default=sa.text("'cv'"), nullable=False),
        sa.Column("file_name", sa.Text(), nullable=False),
        sa.Column("mime_type", sa.Text(), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("sha256", sa.Text(), nullable=False),
        sa.Column("storage_path", sa.Text(), nullable=False),
        sa.Column("pages", sa.SmallInteger()),
        sa.Column("plain_text", sa.Text(), nullable=False),
        _json("links", "[]"),
        sa.Column("status", sa.Text(), server_default=sa.text("'uploaded'"), nullable=False),
        sa.Column("error", sa.Text()),
        sa.Column("draft", postgresql.JSONB()),
        sa.Column("read_by", sa.Text()),
        sa.Column("reading_since", sa.DateTime(timezone=True)),
        sa.Column("next_try_at", sa.DateTime(timezone=True)),
        sa.Column("read_at", sa.DateTime(timezone=True)),
        sa.Column("applied_at", sa.DateTime(timezone=True)),
        *_timestamps(),
        sa.PrimaryKeyConstraint("id", name="pk_documents"),
        sa.UniqueConstraint("user_id", "sha256", name="uq_documents_user_id_sha256"),
        sa.CheckConstraint("kind in ('cv')", name=op.f("ck_documents_kind_known")),
        sa.CheckConstraint(
            "status in ('uploaded', 'reading', 'waiting', 'ready', 'failed')",
            name=op.f("ck_documents_status_known"),
        ),
        schema=SCHEMA,
    )

    op.create_table(
        "profile_items",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), nullable=False),
        *_user_id("profile_items"),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("position", sa.SmallInteger(), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("organization", sa.Text()),
        sa.Column("location", sa.Text()),
        sa.Column("start_date", sa.Text()),
        sa.Column("end_date", sa.Text()),
        sa.Column("is_current", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("url", sa.Text()),
        _text_list("highlights"),
        *_timestamps(),
        sa.PrimaryKeyConstraint("id", name="pk_profile_items"),
        sa.CheckConstraint(
            "kind in ('experience', 'education', 'project', 'certificate', 'publication', "
            "'volunteering')",
            name=op.f("ck_profile_items_kind_known"),
        ),
        schema=SCHEMA,
    )
    op.create_index(
        "ix_profile_items_user_id", "profile_items", ["user_id", "kind", "position"], schema=SCHEMA
    )

    op.create_table(
        "profile_skills",
        *_user_id("profile_skills"),
        sa.Column("slug", sa.Text(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("position", sa.SmallInteger(), nullable=False),
        sa.PrimaryKeyConstraint("user_id", "slug", name="pk_profile_skills"),
        schema=SCHEMA,
    )

    op.create_table(
        "profile_languages",
        *_user_id("profile_languages"),
        sa.Column("code", sa.Text(), nullable=False),
        sa.Column("level", sa.Text(), nullable=False),
        sa.Column("position", sa.SmallInteger(), nullable=False),
        sa.PrimaryKeyConstraint("user_id", "code", name="pk_profile_languages"),
        sa.CheckConstraint(
            "level in ('a1', 'a2', 'b1', 'b2', 'c1', 'c2', 'native')",
            name=op.f("ck_profile_languages_level_known"),
        ),
        schema=SCHEMA,
    )

    # Pasted ads belong to the person who pasted them and come from no board.
    op.alter_column("jobs", "company_id", nullable=True, schema=SCHEMA)
    op.add_column("jobs", sa.Column("added_by", postgresql.UUID(as_uuid=True)), schema=SCHEMA)
    op.create_foreign_key(
        "fk_jobs_added_by_profiles",
        "jobs",
        "profiles",
        ["added_by"],
        ["user_id"],
        source_schema=SCHEMA,
        referent_schema=SCHEMA,
        ondelete="CASCADE",
    )
    op.create_index(
        "ix_jobs_added_by",
        "jobs",
        ["added_by"],
        schema=SCHEMA,
        postgresql_where=sa.text("added_by is not null"),
    )
    # The version of the reading rules that last read the ad. 0 means it needs reading.
    op.add_column(
        "jobs",
        sa.Column("reader_version", sa.SmallInteger(), server_default=sa.text("0"), nullable=False),
        schema=SCHEMA,
    )

    op.create_table(
        "job_requirements",
        sa.Column("job_id", sa.BigInteger(), nullable=False),
        sa.Column("source", sa.Text(), nullable=False),
        _json("must", "[]"),
        _json("nice", "[]"),
        _json("languages", "[]"),
        _json("conditions", "[]"),
        _text_list("must_skills"),
        _text_list("nice_skills"),
        _text_list("mentioned_skills"),
        sa.Column("finnish", sa.Text(), nullable=False),
        sa.Column("years", sa.SmallInteger()),
        sa.Column("seniority", sa.Text()),
        # English version of an ad in another language: summary, must-haves, nice-to-haves.
        sa.Column("english", postgresql.JSONB()),
        sa.Column("english_by", sa.Text()),
        sa.Column("english_at", sa.DateTime(timezone=True)),
        sa.Column(
            "read_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.PrimaryKeyConstraint("job_id", name="pk_job_requirements"),
        sa.ForeignKeyConstraint(
            ["job_id"],
            [f"{SCHEMA}.jobs.id"],
            name="fk_job_requirements_job_id_jobs",
            ondelete="CASCADE",
        ),
        sa.CheckConstraint(
            "finnish in ('required', 'likely', 'plus', 'not_required', 'not_mentioned')",
            name=op.f("ck_job_requirements_finnish_known"),
        ),
        sa.CheckConstraint(
            "seniority is null or seniority in ('intern', 'junior', 'mid', 'senior', 'lead')",
            name=op.f("ck_job_requirements_seniority_known"),
        ),
        schema=SCHEMA,
    )
    op.create_index("ix_job_requirements_finnish", "job_requirements", ["finnish"], schema=SCHEMA)
    op.create_index(
        "ix_job_requirements_must_skills",
        "job_requirements",
        ["must_skills"],
        postgresql_using="gin",
        schema=SCHEMA,
    )

    # Numbers only: no prompt or answer is ever stored here.
    op.create_table(
        "model_calls",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True)),
        sa.Column("purpose", sa.Text(), nullable=False),
        sa.Column("provider", sa.Text(), nullable=False),
        sa.Column("model", sa.Text(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("input_tokens", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("output_tokens", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("milliseconds", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("error", sa.Text()),
        sa.Column("retry_at", sa.DateTime(timezone=True)),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.PrimaryKeyConstraint("id", name="pk_model_calls"),
        sa.ForeignKeyConstraint(
            ["user_id"],
            [f"{SCHEMA}.profiles.user_id"],
            name="fk_model_calls_user_id_profiles",
            ondelete="SET NULL",
        ),
        schema=SCHEMA,
    )
    op.create_index("ix_model_calls_created_at", "model_calls", ["created_at"], schema=SCHEMA)

    op.create_table(
        "daily_usage",
        *_user_id("daily_usage"),
        sa.Column("action", sa.Text(), nullable=False),
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("used", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("user_id", "action", "day", name="pk_daily_usage"),
        schema=SCHEMA,
    )

    # Someone waiting for their CV goes before the job boards.
    op.add_column(
        "tasks",
        sa.Column("priority", sa.SmallInteger(), server_default=sa.text("0"), nullable=False),
        schema=SCHEMA,
    )

    for table in TABLES:
        op.execute(f"alter table {SCHEMA}.{table} enable row level security")

    # A private bucket for CVs. The API stores and reads files with the person's own token, so
    # these policies are what keeps one person out of another's folder. Supabase Storage isn't
    # there in plain Postgres (CI, local), and a failure here shouldn't stop the tables above.
    op.execute(
        """
        do $$
        begin
          if to_regclass('storage.objects') is null or to_regclass('storage.buckets') is null then
            return;
          end if;
          insert into storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
          values (
            'cvs', 'cvs', false, 4194304,
            array[
              'application/pdf',
              'application/vnd.openxmlformats-officedocument.wordprocessingml.document'
            ]
          )
          on conflict (id) do update
            set public = false,
                file_size_limit = excluded.file_size_limit,
                allowed_mime_types = excluded.allowed_mime_types;
          execute 'drop policy if exists "People read their own CVs" on storage.objects';
          execute 'drop policy if exists "People add their own CVs" on storage.objects';
          execute 'drop policy if exists "People delete their own CVs" on storage.objects';
          execute $policy$
            create policy "People read their own CVs" on storage.objects for select to authenticated
            using (bucket_id = 'cvs' and (storage.foldername(name))[1] = (select auth.uid())::text)
          $policy$;
          execute $policy$
            create policy "People add their own CVs" on storage.objects for insert to authenticated
            with check (bucket_id = 'cvs' and (storage.foldername(name))[1] = (select auth.uid())::text)
          $policy$;
          execute $policy$
            create policy "People delete their own CVs" on storage.objects for delete to authenticated
            using (bucket_id = 'cvs' and (storage.foldername(name))[1] = (select auth.uid())::text)
          $policy$;
        exception when others then
          raise warning 'The cvs bucket needs a look: %', sqlerrm;
        end
        $$;
        """
    )


def downgrade() -> None:
    # The bucket stays: it may hold people's files, and Supabase only deletes empty buckets.
    op.execute(
        """
        do $$
        begin
          if to_regclass('storage.objects') is not null then
            execute 'drop policy if exists "People read their own CVs" on storage.objects';
            execute 'drop policy if exists "People add their own CVs" on storage.objects';
            execute 'drop policy if exists "People delete their own CVs" on storage.objects';
          end if;
        end
        $$;
        """
    )
    op.drop_column("tasks", "priority", schema=SCHEMA)
    op.drop_table("daily_usage", schema=SCHEMA)
    op.drop_table("model_calls", schema=SCHEMA)
    op.drop_table("job_requirements", schema=SCHEMA)
    op.drop_column("jobs", "reader_version", schema=SCHEMA)
    op.execute(f"delete from {SCHEMA}.jobs where company_id is null")
    op.drop_index("ix_jobs_added_by", "jobs", schema=SCHEMA)
    op.drop_constraint("fk_jobs_added_by_profiles", "jobs", schema=SCHEMA)
    op.drop_column("jobs", "added_by", schema=SCHEMA)
    op.alter_column("jobs", "company_id", nullable=False, schema=SCHEMA)
    op.drop_table("profile_languages", schema=SCHEMA)
    op.drop_table("profile_skills", schema=SCHEMA)
    op.drop_table("profile_items", schema=SCHEMA)
    op.drop_table("documents", schema=SCHEMA)
    op.drop_column("profiles", "links", schema=SCHEMA)
