"""Emails that welcome people, tell them what closes tomorrow and sum up their week.

The scheduler's job in the database gets the new name of the app, too.

Revision ID: 0020
Revises: 0019
Create Date: 2026-12-25
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0020"
down_revision: str | None = "0019"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SCHEMA = "app"
NAME = "ck_emails_kind_known"
OLD_JOB, NEW_JOB = "careerpilot-tick", "landswell-tick"


def _allow(*kinds: str) -> None:
    op.drop_constraint(op.f(NAME), "emails", schema=SCHEMA, type_="check")
    listed = ", ".join(f"'{kind}'" for kind in kinds)
    op.create_check_constraint(op.f(NAME), "emails", f"kind in ({listed})", schema=SCHEMA)


def _rename_job(old: str, new: str) -> None:
    """Both steps or none, so the scheduler never stands still over a name."""
    op.execute(
        f"""
        do $$
        begin
          if to_regnamespace('cron') is not null then
            begin
              if exists (select 1 from cron.job where jobname = '{old}') then
                perform cron.schedule('{new}', '* * * * *', 'select app.call_tick()');
                perform cron.unschedule('{old}');
              end if;
            exception when others then
              raise notice 'Left the name of the job as it is: %', sqlerrm;
            end;
          end if;
        end
        $$;
        """
    )


def upgrade() -> None:
    for switch in ("closing_enabled", "weekly_enabled"):
        op.add_column(
            "preferences",
            sa.Column(switch, sa.Boolean(), server_default=sa.text("true"), nullable=False),
            schema=SCHEMA,
        )
    _allow("welcome", "daily", "alert", "closing", "week", "owner", "message")
    _rename_job(OLD_JOB, NEW_JOB)


def downgrade() -> None:
    _rename_job(NEW_JOB, OLD_JOB)
    op.execute(f"delete from {SCHEMA}.emails where kind in ('welcome', 'closing', 'week')")
    _allow("daily", "alert", "owner", "message")
    for switch in ("weekly_enabled", "closing_enabled"):
        op.drop_column("preferences", switch, schema=SCHEMA)
