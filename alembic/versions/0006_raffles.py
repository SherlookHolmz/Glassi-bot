"""Create channel raffle and participant tables.

Revision ID: 0006_raffles
Revises: 0005_scheduled_publishes
Create Date: 2026-12-08
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0006_raffles"
down_revision = "0005_scheduled_publishes"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "raffles",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("created_by_user_id", sa.Integer(), nullable=False),
        sa.Column("channel_id", sa.BigInteger(), nullable=False),
        sa.Column("channel_title", sa.String(length=255), nullable=False),
        sa.Column("channel_username", sa.String(length=64), nullable=True),
        sa.Column("post_message_id", sa.BigInteger(), nullable=True),
        sa.Column("prize", sa.String(length=500), nullable=False),
        sa.Column("closes_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False, server_default="open"),
        sa.Column("winner_user_id", sa.BigInteger(), nullable=True),
        sa.Column("winner_display_name", sa.String(length=256), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.current_timestamp(),
            nullable=False,
        ),
        sa.CheckConstraint(
            "status IN ('open', 'closing', 'completed', 'failed')",
            name="ck_raffles_status",
        ),
        sa.ForeignKeyConstraint(
            ["created_by_user_id"], ["user_accounts.id"], ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_raffles_due", "raffles", ["status", "closes_at"], unique=False)

    op.create_table(
        "raffle_entries",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("raffle_id", sa.Integer(), nullable=False),
        sa.Column("telegram_user_id", sa.BigInteger(), nullable=False),
        sa.Column("display_name", sa.String(length=256), nullable=False),
        sa.Column("username", sa.String(length=64), nullable=True),
        sa.Column("dice_value", sa.Integer(), nullable=True),
        sa.Column("status", sa.String(length=16), nullable=False, server_default="rolling"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.current_timestamp(),
            nullable=False,
        ),
        sa.CheckConstraint(
            "status IN ('rolling', 'completed', 'failed')",
            name="ck_raffle_entries_status",
        ),
        sa.CheckConstraint(
            "dice_value IS NULL OR dice_value BETWEEN 1 AND 64",
            name="ck_raffle_entries_dice_value",
        ),
        sa.ForeignKeyConstraint(["raffle_id"], ["raffles.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("raffle_id", "telegram_user_id", name="uq_raffle_entries_user"),
    )
    op.create_index(
        "ix_raffle_entries_winners",
        "raffle_entries",
        ["raffle_id", "dice_value"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_raffle_entries_winners", table_name="raffle_entries")
    op.drop_table("raffle_entries")
    op.drop_index("ix_raffles_due", table_name="raffles")
    op.drop_table("raffles")
