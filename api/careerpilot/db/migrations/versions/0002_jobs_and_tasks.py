"""Companies, jobs, job postings, the task queue and the scheduler that drives it.

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-21
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SCHEMA = "app"
TEXT_LIST_DEFAULT = sa.text("'{}'")

JOB_SEARCH_VECTOR = (
    "setweight(to_tsvector('english', coalesce(title, '')), 'A') || "
    "setweight(to_tsvector('english', coalesce(company_name, '')), 'B') || "
    "setweight(to_tsvector('english', coalesce(department, '')), 'C') || "
    "setweight(to_tsvector('english', coalesce(location_text, '')), 'C') || "
    "setweight(to_tsvector('english', left(coalesce(description_text, ''), 20000)), 'D')"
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


def _now(name: str) -> sa.Column:
    return sa.Column(name, sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False)


def upgrade() -> None:
    op.create_table(
        "companies",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), nullable=False),
        sa.Column("slug", sa.Text(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("website", sa.Text()),
        sa.Column("country", sa.Text()),
        sa.Column("ats", sa.Text(), nullable=False),
        sa.Column("board_token", sa.Text(), nullable=False),
        sa.Column("region", sa.Text(), server_default=sa.text("'us'"), nullable=False),
        sa.Column("on_watchlist", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column(
            "fetch_interval_minutes", sa.Integer(), server_default=sa.text("240"), nullable=False
        ),
        _now("next_fetch_at"),
        sa.Column("last_fetched_at", sa.DateTime(timezone=True)),
        sa.Column("last_success_at", sa.DateTime(timezone=True)),
        sa.Column("last_error", sa.Text()),
        sa.Column("open_jobs", sa.Integer(), server_default=sa.text("0"), nullable=False),
        *_timestamps(),
        sa.PrimaryKeyConstraint("id", name="pk_companies"),
        sa.UniqueConstraint("slug", name="uq_companies_slug"),
        sa.UniqueConstraint("ats", "board_token", name="uq_companies_ats_board_token"),
        sa.CheckConstraint(
            "ats in ('greenhouse', 'lever', 'ashby', 'recruitee', 'teamtailor')",
            name=op.f("ck_companies_ats_known"),
        ),
        sa.CheckConstraint("region in ('us', 'eu')", name=op.f("ck_companies_region_known")),
        schema=SCHEMA,
    )

    op.create_table(
        "jobs",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), nullable=False),
        sa.Column("company_id", sa.BigInteger(), nullable=False),
        sa.Column("company_name", sa.Text(), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("department", sa.Text()),
        sa.Column("location_text", sa.Text()),
        sa.Column(
            "countries",
            postgresql.ARRAY(sa.Text()),
            server_default=TEXT_LIST_DEFAULT,
            nullable=False,
        ),
        sa.Column(
            "cities", postgresql.ARRAY(sa.Text()), server_default=TEXT_LIST_DEFAULT, nullable=False
        ),
        sa.Column("location_scope", sa.Text(), server_default=sa.text("'unknown'"), nullable=False),
        sa.Column("work_mode", sa.Text()),
        sa.Column("employment_type", sa.Text()),
        sa.Column("description_html", sa.Text(), server_default=sa.text("''"), nullable=False),
        sa.Column("description_text", sa.Text(), server_default=sa.text("''"), nullable=False),
        sa.Column("language", sa.Text()),
        sa.Column("url", sa.Text(), nullable=False),
        sa.Column("apply_url", sa.Text()),
        sa.Column("canonical_url", sa.Text(), nullable=False),
        sa.Column("fingerprint", sa.Text(), nullable=False),
        sa.Column("published_at", sa.DateTime(timezone=True)),
        _now("listed_at"),
        _now("first_seen_at"),
        _now("last_seen_at"),
        sa.Column("closed_at", sa.DateTime(timezone=True)),
        sa.Column(
            "search_vector",
            postgresql.TSVECTOR(),
            sa.Computed(JOB_SEARCH_VECTOR, persisted=True),
            nullable=False,
        ),
        *_timestamps(),
        sa.PrimaryKeyConstraint("id", name="pk_jobs"),
        sa.ForeignKeyConstraint(
            ["company_id"],
            [f"{SCHEMA}.companies.id"],
            name="fk_jobs_company_id_companies",
            ondelete="CASCADE",
        ),
        sa.UniqueConstraint("fingerprint", name="uq_jobs_fingerprint"),
        sa.CheckConstraint(
            "work_mode is null or work_mode in ('onsite', 'hybrid', 'remote')",
            name=op.f("ck_jobs_work_mode_known"),
        ),
        sa.CheckConstraint(
            "location_scope in ('europe', 'global', 'outside', 'unknown')",
            name=op.f("ck_jobs_location_scope_known"),
        ),
        sa.CheckConstraint(
            "employment_type is null or employment_type in "
            "('full_time', 'part_time', 'contract', 'internship', 'thesis')",
            name=op.f("ck_jobs_employment_type_known"),
        ),
        schema=SCHEMA,
    )
    op.create_index(
        "ix_jobs_search_vector",
        "jobs",
        ["search_vector"],
        postgresql_using="gin",
        schema=SCHEMA,
    )
    op.create_index(
        "ix_jobs_countries", "jobs", ["countries"], postgresql_using="gin", schema=SCHEMA
    )
    op.create_index(
        "ix_jobs_open_listed",
        "jobs",
        ["closed_at", sa.text("listed_at desc"), "id"],
        schema=SCHEMA,
    )
    op.create_index("ix_jobs_company_id", "jobs", ["company_id"], schema=SCHEMA)
    op.create_index("ix_jobs_canonical_url", "jobs", ["canonical_url"], schema=SCHEMA)

    op.create_table(
        "job_postings",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), nullable=False),
        sa.Column("job_id", sa.BigInteger(), nullable=False),
        sa.Column("company_id", sa.BigInteger(), nullable=False),
        sa.Column("source", sa.Text(), nullable=False),
        sa.Column("external_id", sa.Text(), nullable=False),
        sa.Column("url", sa.Text(), nullable=False),
        sa.Column("content_hash", sa.Text(), nullable=False),
        sa.Column("raw", postgresql.JSONB(), nullable=False),
        _now("first_seen_at"),
        _now("last_seen_at"),
        sa.Column("closed_at", sa.DateTime(timezone=True)),
        sa.PrimaryKeyConstraint("id", name="pk_job_postings"),
        sa.ForeignKeyConstraint(
            ["job_id"],
            [f"{SCHEMA}.jobs.id"],
            name="fk_job_postings_job_id_jobs",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["company_id"],
            [f"{SCHEMA}.companies.id"],
            name="fk_job_postings_company_id_companies",
            ondelete="CASCADE",
        ),
        sa.UniqueConstraint("source", "external_id", name="uq_job_postings_source_external_id"),
        schema=SCHEMA,
    )
    op.create_index("ix_job_postings_job_id", "job_postings", ["job_id"], schema=SCHEMA)
    op.create_index(
        "ix_job_postings_company_open",
        "job_postings",
        ["company_id", "closed_at"],
        schema=SCHEMA,
    )

    op.create_table(
        "tasks",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column(
            "payload",
            postgresql.JSONB(),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column("status", sa.Text(), server_default=sa.text("'queued'"), nullable=False),
        sa.Column("attempts", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("max_attempts", sa.Integer(), server_default=sa.text("4"), nullable=False),
        _now("run_after"),
        sa.Column("leased_until", sa.DateTime(timezone=True)),
        sa.Column("idempotency_key", sa.Text(), nullable=False),
        sa.Column("last_error", sa.Text()),
        sa.Column("finished_at", sa.DateTime(timezone=True)),
        *_timestamps(),
        sa.PrimaryKeyConstraint("id", name="pk_tasks"),
        sa.UniqueConstraint("idempotency_key", name="uq_tasks_idempotency_key"),
        sa.CheckConstraint(
            "status in ('queued', 'running', 'done', 'failed')", name=op.f("ck_tasks_status_known")
        ),
        schema=SCHEMA,
    )
    op.create_index("ix_tasks_due", "tasks", ["status", "run_after"], schema=SCHEMA)

    op.create_table(
        "internal_settings",
        sa.Column("key", sa.Text(), nullable=False),
        sa.Column("value", sa.Text(), nullable=False),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.PrimaryKeyConstraint("key", name="pk_internal_settings"),
        schema=SCHEMA,
    )

    # The secret Supabase Cron sends with each tick. It's made here, inside the database, so
    # nobody has to copy it anywhere: the cron job reads it from this table and the API checks
    # the header against the same row. gen_random_uuid() uses a strong random source.
    op.execute(
        f"""
        insert into {SCHEMA}.internal_settings (key, value) values
          ('tick_secret', replace(gen_random_uuid()::text || gen_random_uuid()::text, '-', '')),
          ('tick_url', '')
        """
    )

    # Same defence in depth as 0001: RLS on, and no policies, because only the API (the table
    # owner) reads these tables.
    for table in ("companies", "jobs", "job_postings", "tasks", "internal_settings"):
        op.execute(f"alter table {SCHEMA}.{table} enable row level security")

    # Supabase Cron calls the API's tick endpoint every minute. pg_cron and pg_net exist on
    # Supabase but not in plain Postgres (CI, local), so each step checks first. Setting
    # tick_url turns the calls on; an empty URL means the job runs and does nothing.
    op.execute(
        f"""
        create or replace function {SCHEMA}.call_tick() returns void
        language plpgsql
        security definer
        set search_path = ''
        as $$
        declare
          tick_url text;
          tick_secret text;
        begin
          select value into tick_url from {SCHEMA}.internal_settings where key = 'tick_url';
          select value into tick_secret from {SCHEMA}.internal_settings where key = 'tick_secret';
          if coalesce(tick_url, '') = '' then
            return;
          end if;
          perform net.http_post(
            url := tick_url,
            body := '{{}}'::jsonb,
            headers := jsonb_build_object(
              'Content-Type', 'application/json',
              'X-Tick-Secret', tick_secret
            ),
            timeout_milliseconds := 55000
          );
        end
        $$
        """
    )
    op.execute(f"revoke all on function {SCHEMA}.call_tick() from public")
    op.execute(
        """
        do $$
        begin
          if exists (select 1 from pg_available_extensions where name = 'pg_cron')
             and exists (select 1 from pg_available_extensions where name = 'pg_net') then
            begin
              create extension if not exists pg_cron;
              create extension if not exists pg_net;
            exception when others then
              raise notice 'Skipped the scheduler: %', sqlerrm;
            end;
          end if;
          if to_regnamespace('cron') is not null and to_regnamespace('net') is not null then
            begin
              perform cron.schedule('careerpilot-tick', '* * * * *', 'select app.call_tick()');
            exception when others then
              raise notice 'Skipped the scheduler: %', sqlerrm;
            end;
          end if;
        end
        $$;
        """
    )


def downgrade() -> None:
    op.execute(
        """
        do $$
        begin
          -- Nested, because PL/pgSQL plans a whole condition and cron.job may not exist.
          if to_regnamespace('cron') is not null then
            if exists (select 1 from cron.job where jobname = 'careerpilot-tick') then
              perform cron.unschedule('careerpilot-tick');
            end if;
          end if;
        end
        $$;
        """
    )
    op.execute(f"drop function if exists {SCHEMA}.call_tick()")
    op.drop_table("internal_settings", schema=SCHEMA)
    op.drop_table("tasks", schema=SCHEMA)
    op.drop_table("job_postings", schema=SCHEMA)
    op.drop_table("jobs", schema=SCHEMA)
    op.drop_table("companies", schema=SCHEMA)
