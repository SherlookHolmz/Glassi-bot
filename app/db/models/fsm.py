from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, Index, JSON, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class FsmRecord(Base):
    """Persistent aiogram FSM state and JSON data for one complete StorageKey."""

    __tablename__ = "fsm_records"
    __table_args__ = (Index("ix_fsm_records_updated_at", "updated_at"),)

    key_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    key_payload: Mapped[dict[str, object]] = mapped_column(JSON, nullable=False)
    state: Mapped[str | None] = mapped_column(String(255), nullable=True)
    data: Mapped[dict[str, object]] = mapped_column(JSON, nullable=False, default=dict)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.current_timestamp(),
        onupdate=func.current_timestamp(),
    )
