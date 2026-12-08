"""Add message drafts, personal templates, and idempotent publish batches.

Revision ID: 0003_message_studio
Revises: 0002_core_entities
Create Date: 2026-12-06
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0003_message_studio"
down_revision = "0002_core_entities"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "message_drafts",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("created_by_user_id", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(length=120), nullable=False),
        sa.Column(
            "template_kind",
            sa.String(length=24),
            server_default=sa.text("'none'"),
            nullable=False,
        ),
        sa.Column(
            "content_type",
            sa.String(length=16),
            server_default=sa.text("'text'"),
            nullable=False,
        ),
        sa.Column("text_html", sa.Text(), nullable=True),
        sa.Column("buttons_json", sa.JSON(), nullable=False),
        sa.Column("media_json", sa.JSON(), nullable=False),
        sa.Column(
            "disable_notification",
            sa.Boolean(),
            server_default=sa.text("false"),
            nullable=False,
        ),
        sa.Column(
            "status",
            sa.String(length=16),
            server_default=sa.text("'draft'"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "content_type IN ('text', 'photo', 'video', 'document', 'album')",
            name="ck_message_drafts_content_type",
        ),
        sa.CheckConstraint(
            "status IN ('draft', 'published', 'archived')",
            name="ck_message_drafts_status",
        ),
        sa.CheckConstraint(
            "template_kind IN "
            "('none', 'ad', 'announcement', 'discount', 'product', 'giveaway', 'custom')",
            name="ck_message_drafts_template_kind",
        ),
        sa.ForeignKeyConstraint(
            ["created_by_user_id"],
            ["user_accounts.id"],
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_message_drafts_owner_status_updated",
        "message_drafts",
        ["created_by_user_id", "status", "updated_at"],
        unique=False,
    )

    op.create_table(
        "message_templates",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("created_by_user_id", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(length=120), nullable=False),
        sa.Column(
            "template_kind",
            sa.String(length=24),
            server_default=sa.text("'custom'"),
            nullable=False,
        ),
        sa.Column("text_html", sa.Text(), nullable=True),
        sa.Column("buttons_json", sa.JSON(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "template_kind IN "
            "('ad', 'announcement', 'discount', 'product', 'giveaway', 'custom')",
            name="ck_message_templates_kind",
        ),
        sa.ForeignKeyConstraint(
            ["created_by_user_id"],
            ["user_accounts.id"],
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_message_templates_owner_updated",
        "message_templates",
        ["created_by_user_id", "updated_at"],
        unique=False,
    )

    op.create_table(
        "publish_batches",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("batch_key", sa.String(length=96), nullable=False),
        sa.Column("draft_id", sa.Integer(), nullable=False),
        sa.Column("created_by_user_id", sa.Integer(), nullable=False),
        sa.Column(
            "status",
            sa.String(length=24),
            server_default=sa.text("'running'"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "status IN ('running', 'completed', 'partial', 'failed', 'requires_attention')",
            name="ck_publish_batches_status",
        ),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["user_accounts.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["draft_id"], ["message_drafts.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("batch_key", name="uq_publish_batches_key"),
    )
    op.create_index(
        "ix_publish_batches_draft_created",
        "publish_batches",
        ["draft_id", "created_at"],
        unique=False,
    )

    op.create_table(
        "publish_attempts",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("batch_id", sa.Integer(), nullable=False),
        sa.Column("destination_id", sa.Integer(), nullable=False),
        sa.Column(
            "status",
            sa.String(length=16),
            server_default=sa.text("'pending'"),
            nullable=False,
        ),
        sa.Column("telegram_message_id", sa.BigInteger(), nullable=True),
        sa.Column("telegram_message_ids_json", sa.JSON(), nullable=False),
        sa.Column("error_message", sa.String(length=500), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "status IN ('pending', 'sending', 'sent', 'failed', 'unknown')",
            name="ck_publish_attempts_status",
        ),
        sa.ForeignKeyConstraint(["batch_id"], ["publish_batches.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["destination_id"], ["destinations.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("batch_id", "destination_id", name="uq_publish_attempts_batch_dest"),
    )
    op.create_index(
        "ix_publish_attempts_batch_status",
        "publish_attempts",
        ["batch_id", "status"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_publish_attempts_batch_status", table_name="publish_attempts")
    op.drop_table("publish_attempts")
    op.drop_index("ix_publish_batches_draft_created", table_name="publish_batches")
    op.drop_table("publish_batches")
    op.drop_index("ix_message_templates_owner_updated", table_name="message_templates")
    op.drop_table("message_templates")
    op.drop_index("ix_message_drafts_owner_status_updated", table_name="message_drafts")
    op.drop_table("message_drafts")
