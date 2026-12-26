"""Certificates, diplomas and references, which of them go along with an application, and what
people tell about themselves beyond their CV.

Revision ID: 0025
Revises: 0024
Create Date: 2026-12-26
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID

revision: str = "0025"
down_revision: str | None = "0024"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SCHEMA = "app"


def upgrade() -> None:
    op.create_table(
        "attachments",
        sa.Column(
            "id",
            UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("user_id", UUID(as_uuid=True), nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("title", sa.Text()),
        sa.Column("issuer", sa.Text()),
        sa.Column("issued_on", sa.Text()),
        sa.Column("language", sa.Text()),
        sa.Column("link", sa.Text()),
        sa.Column("file_name", sa.Text(), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("pages", sa.SmallInteger(), nullable=False),
        sa.Column("sha256", sa.Text(), nullable=False),
        sa.Column("storage_path", sa.Text(), nullable=False),
        sa.Column("signed", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("is_scan", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("plain_text", sa.Text(), server_default=sa.text("''"), nullable=False),
        sa.Column("private", JSONB(), server_default=sa.text("'[]'::jsonb"), nullable=False),
        sa.Column("covered", JSONB(), server_default=sa.text("'[]'::jsonb"), nullable=False),
        sa.Column("covered_bytes", sa.Integer()),
        sa.Column("read_by", sa.Text()),
        sa.Column("checked_at", sa.DateTime(timezone=True)),
        sa.Column("declined", ARRAY(sa.Text()), server_default=sa.text("'{}'"), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.PrimaryKeyConstraint("id", name="pk_attachments"),
        sa.UniqueConstraint("user_id", "sha256", name="uq_attachments_user_id_sha256"),
        sa.ForeignKeyConstraint(
            ["user_id"],
            [f"{SCHEMA}.profiles.user_id"],
            name="fk_attachments_user_id_profiles",
            ondelete="CASCADE",
        ),
        sa.CheckConstraint(
            "kind in ('work_certificate', 'diploma', 'transcript', 'certificate', 'language', "
            "'reference', 'work_sample', 'other')",
            name=op.f("ck_attachments_kind_known"),
        ),
        schema=SCHEMA,
    )
    op.execute(f"alter table {SCHEMA}.attachments enable row level security")
    # What goes along, in its order. Null until someone chooses.
    op.add_column("applications", sa.Column("pack", JSONB()), schema=SCHEMA)

    op.add_column(
        "profiles",
        sa.Column("stories", JSONB(), server_default=sa.text("'[]'::jsonb"), nullable=False),
        schema=SCHEMA,
    )

    # A scan can be larger than what our server takes at once. Such a file goes from the browser
    # straight into its owner's folder, and the server makes a lighter copy of it.
    op.execute(
        """
        do $$
        begin
          if to_regclass('storage.buckets') is null then
            return;
          end if;
          update storage.buckets set file_size_limit = 20971520 where id = 'cvs';
        exception when others then
          raise warning 'The cvs bucket still has its old limit: %', sqlerrm;
        end
        $$;
        """
    )


def downgrade() -> None:
    op.execute(
        """
        do $$
        begin
          if to_regclass('storage.buckets') is not null then
            update storage.buckets set file_size_limit = 4194304 where id = 'cvs';
          end if;
        end
        $$;
        """
    )
    op.drop_column("profiles", "stories", schema=SCHEMA)
    op.drop_column("applications", "pack", schema=SCHEMA)
    op.drop_table("attachments", schema=SCHEMA)
