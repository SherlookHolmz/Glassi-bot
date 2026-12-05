"""Create persistent FSM storage.

Revision ID: 0001_fsm_records
Revises:
Create Date: 2026-12-05
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0001_fsm_records"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "fsm_records",
        sa.Column("key_hash", sa.String(length=64), nullable=False),
        sa.Column("key_payload", sa.JSON(), nullable=False),
        sa.Column("state", sa.String(length=255), nullable=True),
        sa.Column("data", sa.JSON(), nullable=False),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("key_hash"),
    )
    op.create_index(
        "ix_fsm_records_updated_at",
        "fsm_records",
        ["updated_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_fsm_records_updated_at", table_name="fsm_records")
    op.drop_table("fsm_records")
