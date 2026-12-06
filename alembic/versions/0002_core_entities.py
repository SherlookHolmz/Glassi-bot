"""Add authorized users and verified Telegram destinations.

Revision ID: 0002_core_entities
Revises: 0001_fsm_records
Create Date: 2026-12-06
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0002_core_entities"
down_revision = "0001_fsm_records"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "user_accounts",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("telegram_user_id", sa.BigInteger(), nullable=False),
        sa.Column("role", sa.String(length=16), nullable=False),
        sa.Column("username", sa.String(length=64), nullable=True),
        sa.Column("first_name", sa.String(length=128), nullable=False),
        sa.Column("last_name", sa.String(length=128), nullable=True),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("added_by_user_id", sa.Integer(), nullable=True),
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
            "telegram_user_id > 0",
            name="ck_user_accounts_telegram_id_positive",
        ),
        sa.CheckConstraint("role IN ('owner', 'admin')", name="ck_user_accounts_role"),
        sa.ForeignKeyConstraint(
            ["added_by_user_id"],
            ["user_accounts.id"],
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("telegram_user_id"),
    )
    op.create_index(
        "ix_user_accounts_role_active",
        "user_accounts",
        ["role", "is_active"],
        unique=False,
    )

    op.create_table(
        "destinations",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("destination_key", sa.String(length=64), nullable=False),
        sa.Column("chat_id", sa.BigInteger(), nullable=False),
        sa.Column("message_thread_id", sa.BigInteger(), nullable=True),
        sa.Column("chat_type", sa.String(length=16), nullable=False),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("username", sa.String(length=64), nullable=True),
        sa.Column("is_forum", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("added_by_user_id", sa.Integer(), nullable=False),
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
            "chat_type IN ('channel', 'group', 'supergroup')",
            name="ck_destinations_chat_type",
        ),
        sa.CheckConstraint(
            "message_thread_id IS NULL OR message_thread_id > 0",
            name="ck_destinations_thread_id_positive",
        ),
        sa.ForeignKeyConstraint(
            ["added_by_user_id"],
            ["user_accounts.id"],
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("destination_key", name="uq_destinations_key"),
    )
    op.create_index("ix_destinations_chat_id", "destinations", ["chat_id"], unique=False)
    op.create_index(
        "ix_destinations_active_title",
        "destinations",
        ["is_active", "title"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_destinations_active_title", table_name="destinations")
    op.drop_index("ix_destinations_chat_id", table_name="destinations")
    op.drop_table("destinations")
    op.drop_index("ix_user_accounts_role_active", table_name="user_accounts")
    op.drop_table("user_accounts")
