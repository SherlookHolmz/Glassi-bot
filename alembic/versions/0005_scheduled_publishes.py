"""Create persistent scheduled publishing queue.

Revision ID: 0005_scheduled_publishes
Revises: 0004_user_language
Create Date: 2026-12-08
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0005_scheduled_publishes"
down_revision = "0004_user_language"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "scheduled_publishes",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("draft_id", sa.Integer(), nullable=False),
        sa.Column("created_by_user_id", sa.Integer(), nullable=False),
        sa.Column("destination_ids_json", sa.JSON(), nullable=False),
        sa.Column("run_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("batch_key", sa.String(length=96), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False, server_default="pending"),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.current_timestamp(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.current_timestamp(),
            nullable=False,
        ),
        sa.CheckConstraint(
            "status IN ('pending', 'sending', 'completed', 'partial', 'failed', 'cancelled')",
            name="ck_scheduled_publishes_status",
        ),
        sa.ForeignKeyConstraint(["draft_id"], ["message_drafts.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["created_by_user_id"], ["user_accounts.id"], ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("batch_key", name="uq_scheduled_publishes_batch_key"),
    )
    op.create_index(
        "ix_scheduled_publishes_due",
        "scheduled_publishes",
        ["status", "run_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_scheduled_publishes_due", table_name="scheduled_publishes")
    op.drop_table("scheduled_publishes")
