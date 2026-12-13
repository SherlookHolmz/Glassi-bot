from __future__ import annotations

from datetime import datetime
from enum import StrEnum

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    JSON,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class DraftStatus(StrEnum):
    DRAFT = "draft"
    PUBLISHED = "published"
    ARCHIVED = "archived"


class ContentType(StrEnum):
    TEXT = "text"
    PHOTO = "photo"
    VIDEO = "video"
    DOCUMENT = "document"
    ALBUM = "album"


class TemplateKind(StrEnum):
    NONE = "none"
    AD = "ad"
    ANNOUNCEMENT = "announcement"
    DISCOUNT = "discount"
    PRODUCT = "product"
    GIVEAWAY = "giveaway"
    CUSTOM = "custom"


class PublishBatchStatus(StrEnum):
    RUNNING = "running"
    COMPLETED = "completed"
    PARTIAL = "partial"
    FAILED = "failed"
    REQUIRES_ATTENTION = "requires_attention"


class PublishAttemptStatus(StrEnum):
    PENDING = "pending"
    SENDING = "sending"
    SENT = "sent"
    FAILED = "failed"
    UNKNOWN = "unknown"


class MessageDraft(Base):
    """Persistent message studio draft owned by an authorized user."""

    __tablename__ = "message_drafts"
    __table_args__ = (
        CheckConstraint(
            "content_type IN ('text', 'photo', 'video', 'document', 'album')",
            name="ck_message_drafts_content_type",
        ),
        CheckConstraint(
            "status IN ('draft', 'published', 'archived')",
            name="ck_message_drafts_status",
        ),
        CheckConstraint(
            "template_kind IN "
            "('none', 'ad', 'announcement', 'discount', 'product', 'giveaway', 'custom')",
            name="ck_message_drafts_template_kind",
        ),
        Index(
            "ix_message_drafts_owner_status_updated",
            "created_by_user_id",
            "status",
            "updated_at",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    created_by_user_id: Mapped[int] = mapped_column(
        ForeignKey("user_accounts.id", ondelete="RESTRICT"),
        nullable=False,
    )
    title: Mapped[str] = mapped_column(
        String(120),
        nullable=False,
        default="پیش‌نویس بدون عنوان",
    )
    template_kind: Mapped[str] = mapped_column(
        String(24),
        nullable=False,
        default=TemplateKind.NONE.value,
        server_default=text("'none'"),
    )
    content_type: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        default=ContentType.TEXT.value,
        server_default=text("'text'"),
    )
    text_html: Mapped[str | None] = mapped_column(Text, nullable=True)
    buttons_json: Mapped[list[list[dict[str, str]]]] = mapped_column(
        JSON,
        nullable=False,
        default=list,
    )
    media_json: Mapped[list[dict[str, str]]] = mapped_column(
        JSON,
        nullable=False,
        default=list,
    )
    disable_notification: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=text("false"),
    )
    status: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        default=DraftStatus.DRAFT.value,
        server_default=text("'draft'"),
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


class MessageTemplate(Base):
    """Saved personal reusable template owned by its creator (snapshot copied on apply)."""

    __tablename__ = "message_templates"
    __table_args__ = (
        CheckConstraint(
            "template_kind IN ('ad', 'announcement', 'discount', 'product', 'giveaway', 'custom')",
            name="ck_message_templates_kind",
        ),
        Index(
            "ix_message_templates_owner_updated",
            "created_by_user_id",
            "updated_at",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    created_by_user_id: Mapped[int] = mapped_column(
        ForeignKey("user_accounts.id", ondelete="RESTRICT"),
        nullable=False,
    )
    title: Mapped[str] = mapped_column(String(120), nullable=False)
    template_kind: Mapped[str] = mapped_column(
        String(24),
        nullable=False,
        default=TemplateKind.CUSTOM.value,
        server_default=text("'custom'"),
    )
    text_html: Mapped[str | None] = mapped_column(Text, nullable=True)
    buttons_json: Mapped[list[list[dict[str, str]]]] = mapped_column(
        JSON,
        nullable=False,
        default=list,
    )
    media_json: Mapped[list[dict[str, str]]] = mapped_column(
        JSON,
        nullable=False,
        default=list,
        server_default=text("'[]'"),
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


class PublishBatch(Base):
    """Idempotent publish execution batch triggered by one explicit user confirmation."""

    __tablename__ = "publish_batches"
    __table_args__ = (
        CheckConstraint(
            "status IN ('running', 'completed', 'partial', 'failed', 'requires_attention')",
            name="ck_publish_batches_status",
        ),
        UniqueConstraint("batch_key", name="uq_publish_batches_key"),
        Index("ix_publish_batches_draft_created", "draft_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    batch_key: Mapped[str] = mapped_column(String(96), nullable=False)
    draft_id: Mapped[int] = mapped_column(
        ForeignKey("message_drafts.id", ondelete="CASCADE"),
        nullable=False,
    )
    created_by_user_id: Mapped[int] = mapped_column(
        ForeignKey("user_accounts.id", ondelete="RESTRICT"),
        nullable=False,
    )
    status: Mapped[str] = mapped_column(
        String(24),
        nullable=False,
        default=PublishBatchStatus.RUNNING.value,
        server_default=text("'running'"),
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


class PublishAttempt(Base):
    """Per-destination delivery state machine within a publish batch."""

    __tablename__ = "publish_attempts"
    __table_args__ = (
        CheckConstraint(
            "status IN ('pending', 'sending', 'sent', 'failed', 'unknown')",
            name="ck_publish_attempts_status",
        ),
        UniqueConstraint("batch_id", "destination_id", name="uq_publish_attempts_batch_dest"),
        Index("ix_publish_attempts_batch_status", "batch_id", "status"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    batch_id: Mapped[int] = mapped_column(
        ForeignKey("publish_batches.id", ondelete="CASCADE"),
        nullable=False,
    )
    destination_id: Mapped[int] = mapped_column(
        ForeignKey("destinations.id", ondelete="RESTRICT"),
        nullable=False,
    )
    status: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        default=PublishAttemptStatus.PENDING.value,
        server_default=text("'pending'"),
    )
    telegram_message_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    telegram_message_ids_json: Mapped[list[int]] = mapped_column(
        JSON,
        nullable=False,
        default=list,
    )
    error_message: Mapped[str | None] = mapped_column(String(500), nullable=True)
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
