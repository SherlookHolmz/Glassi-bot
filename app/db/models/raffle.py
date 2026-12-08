from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class Raffle(Base):
    __tablename__ = "raffles"
    __table_args__ = (
        CheckConstraint(
            "status IN ('open', 'closing', 'completed', 'failed')",
            name="ck_raffles_status",
        ),
        Index("ix_raffles_due", "status", "closes_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    created_by_user_id: Mapped[int] = mapped_column(
        ForeignKey("user_accounts.id", ondelete="RESTRICT"),
        nullable=False,
    )
    channel_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    channel_title: Mapped[str] = mapped_column(String(255), nullable=False)
    channel_username: Mapped[str | None] = mapped_column(String(64), nullable=True)
    post_message_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    prize: Mapped[str] = mapped_column(String(500), nullable=False)
    closes_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="open")
    winner_user_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    winner_display_name: Mapped[str | None] = mapped_column(String(256), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.current_timestamp(),
    )


class RaffleEntry(Base):
    __tablename__ = "raffle_entries"
    __table_args__ = (
        UniqueConstraint("raffle_id", "telegram_user_id", name="uq_raffle_entries_user"),
        CheckConstraint(
            "status IN ('rolling', 'completed', 'failed')",
            name="ck_raffle_entries_status",
        ),
        CheckConstraint(
            "dice_value IS NULL OR dice_value BETWEEN 1 AND 64",
            name="ck_raffle_entries_dice_value",
        ),
        Index("ix_raffle_entries_winners", "raffle_id", "dice_value"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    raffle_id: Mapped[int] = mapped_column(
        ForeignKey("raffles.id", ondelete="CASCADE"),
        nullable=False,
    )
    telegram_user_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    display_name: Mapped[str] = mapped_column(String(256), nullable=False)
    username: Mapped[str | None] = mapped_column(String(64), nullable=True)
    dice_value: Mapped[int | None] = mapped_column(Integer, nullable=True)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="rolling")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.current_timestamp(),
    )
