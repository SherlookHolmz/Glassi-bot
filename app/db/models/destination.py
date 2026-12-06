from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class Destination(Base):
    """A verified Telegram channel, group, supergroup, or forum topic."""

    __tablename__ = "destinations"
    __table_args__ = (
        CheckConstraint(
            "chat_type IN ('channel', 'group', 'supergroup')",
            name="ck_destinations_chat_type",
        ),
        CheckConstraint(
            "message_thread_id IS NULL OR message_thread_id > 0",
            name="ck_destinations_thread_id_positive",
        ),
        UniqueConstraint("destination_key", name="uq_destinations_key"),
        Index("ix_destinations_chat_id", "chat_id"),
        Index("ix_destinations_active_title", "is_active", "title"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    destination_key: Mapped[str] = mapped_column(String(64), nullable=False)
    chat_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    message_thread_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    chat_type: Mapped[str] = mapped_column(String(16), nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    username: Mapped[str | None] = mapped_column(String(64), nullable=True)
    is_forum: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=text("false"),
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default=text("true"),
    )
    added_by_user_id: Mapped[int] = mapped_column(
        ForeignKey("user_accounts.id", ondelete="RESTRICT"),
        nullable=False,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.current_timestamp(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.current_timestamp(),
        onupdate=func.current_timestamp(),
    )
