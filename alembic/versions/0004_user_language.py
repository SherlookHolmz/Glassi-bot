"""Persist each control-panel user's preferred language.

Revision ID: 0004_user_language
Revises: 0003_message_studio
Create Date: 2026-12-08
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0004_user_language"
down_revision = "0003_message_studio"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("user_accounts") as batch_op:
        batch_op.add_column(
            sa.Column(
                "language",
                sa.String(length=8),
                server_default=sa.text("'auto'"),
                nullable=False,
            )
        )
        batch_op.create_check_constraint(
            "ck_user_accounts_language",
            "language IN ('auto', 'fa', 'en')",
        )


def downgrade() -> None:
    with op.batch_alter_table("user_accounts") as batch_op:
        batch_op.drop_constraint("ck_user_accounts_language", type_="check")
        batch_op.drop_column("language")
