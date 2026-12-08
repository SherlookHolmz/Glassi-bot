"""Add media snapshots to reusable message templates.

Revision ID: 0007_template_media
Revises: 0006_raffles
Create Date: 2026-12-08
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0007_template_media"
down_revision = "0006_raffles"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "message_templates",
        sa.Column("media_json", sa.JSON(), nullable=False, server_default=sa.text("'[]'")),
    )


def downgrade() -> None:
    op.drop_column("message_templates", "media_json")
