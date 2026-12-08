from __future__ import annotations

import asyncio
from dataclasses import dataclass
import logging
import re
from typing import Any

from aiogram.enums import ChatMemberStatus, ChatType
from aiogram.exceptions import (
    TelegramAPIError,
    TelegramBadRequest,
    TelegramForbiddenError,
    TelegramNetworkError,
    TelegramRetryAfter,
)
from aiogram.types import InputMediaDocument, InputMediaPhoto, InputMediaVideo
from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert as postgres_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.db.models import Destination
from app.db.models.message_draft import (
    ContentType,
    DraftStatus,
    MessageDraft,
    PublishAttempt,
    PublishAttemptStatus,
    PublishBatch,
    PublishBatchStatus,
)
from app.db.models.user_account import UserRole
from app.services.studio import DraftInfo, MessageStudioService
from app.services.studio_validation import (
    MAX_ALBUM_ITEMS,
    ButtonKind,
    ValidationError,
    build_inline_keyboard,
    validate_telegram_html,
)
from app.services.users import UserIdentity

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class PublishAttemptResult:
    destination_id: int
    title: str
    status: PublishAttemptStatus
    telegram_message_id: int | None = None
    telegram_message_ids: tuple[int, ...] = ()
    error: str | None = None


@dataclass(frozen=True, slots=True)
class PublishBatchResult:
    batch_id: int
    batch_key: str
    status: PublishBatchStatus
    replayed: bool
    attempts: list[PublishAttemptResult]


def _enum_value(value: Any) -> str:
    return str(getattr(value, "value", value))


def _friendly_telegram_error(exc: BaseException) -> str:
    if isinstance(exc, TelegramForbiddenError):
        return "ربات به مقصد دسترسی ندارد یا از کانال/گروه حذف شده است."
    if isinstance(exc, TelegramRetryAfter):
        return f"محدودیت نرخ تلگرام (Retry after {exc.retry_after}s)."
    if isinstance(exc, TelegramBadRequest):
        return f"درخواست نامعتبر تلگرام: {str(exc)[:180]}"
    if isinstance(exc, (TelegramNetworkError, TimeoutError, asyncio.TimeoutError, OSError)):
        return "خطای شبکه یا timeout هنگام ارتباط با تلگرام."
    return "خطای نامشخص هنگام ارتباط با Telegram Bot API."


class PublishingService:
    def __init__(self, sessions: async_sessionmaker) -> None:
        self._sessions = sessions
        bind = sessions.kw.get("bind")
        if bind is None or not hasattr(bind, "dialect"):
            raise ValueError("PublishingService requires a bound SQLAlchemy session factory")
        self._dialect = bind.dialect.name
        if self._dialect not in {"sqlite", "postgresql"}:
            raise ValueError("PublishingService supports SQLite and PostgreSQL only")

    @staticmethod
    def validate_draft_for_publish(draft: DraftInfo) -> None:
        """Public preflight API shared by handlers and the publishing service."""
        if not draft.text_html and not draft.media:
            raise ValidationError("پیام خالی است؛ ابتدا متن یا رسانه اضافه کن.")

        media_types = {item.media_type for item in draft.media}
        if not media_types <= {"photo", "video", "document"}:
            raise ValidationError("نوع رسانه در پیش‌نویس پشتیبانی نمی‌شود.")

        if draft.content_type == ContentType.TEXT:
            if draft.media:
                raise ValidationError("پیش‌نویس متنی نباید رسانه ذخیره‌شده داشته باشد.")
            if draft.text_html:
                validate_telegram_html(draft.text_html, is_caption=False)
            return

        if draft.content_type == ContentType.ALBUM:
            if not 2 <= len(draft.media) <= MAX_ALBUM_ITEMS:
                raise ValidationError("آلبوم باید بین ۲ تا ۱۰ رسانه داشته باشد.")
            if draft.buttons:
                raise ValidationError("آلبوم در تلگرام امکان اتصال دکمه Inline ندارد.")
            if "document" in media_types and media_types != {"document"}:
                raise ValidationError("آلبوم اسناد فقط می‌تواند شامل سند باشد.")
            if draft.text_html:
                validate_telegram_html(draft.text_html, is_caption=True)
            return

        expected = draft.content_type.value
        if expected not in {"photo", "video", "document"}:
            raise ValidationError("نوع محتوای پیش‌نویس نامعتبر است.")
        if len(draft.media) != 1 or draft.media[0].media_type != expected:
            raise ValidationError("نوع رسانه با نوع محتوای پیش‌نویس هم‌خوانی ندارد.")
        if draft.text_html:
            validate_telegram_html(draft.text_html, is_caption=True)

    @staticmethod
    def _ensure_ready_to_send(draft: DraftInfo) -> None:
        """Backward-compatible alias; new callers should use the public method."""
        PublishingService.validate_draft_for_publish(draft)

    @staticmethod
    async def _send_to_chat(
        bot: Any,
        *,
        chat_id: int,
        message_thread_id: int | None,
        draft: DraftInfo,
    ) -> list[int]:
        markup = build_inline_keyboard(draft.buttons)
        common: dict[str, Any] = {
            "chat_id": chat_id,
            "disable_notification": draft.disable_notification,
        }
        if message_thread_id is not None:
            common["message_thread_id"] = message_thread_id

        if draft.content_type == ContentType.TEXT:
            sent = await bot.send_message(
                **common,
                text=draft.text_html or "",
                parse_mode="HTML",
                reply_markup=markup,
            )
            return [int(sent.message_id)]

        if draft.content_type == ContentType.ALBUM:
            media_group = []
            for idx, item in enumerate(draft.media):
                caption = draft.text_html if idx == 0 else None
                parse_mode = "HTML" if idx == 0 and draft.text_html else None
                if item.media_type == "photo":
                    media_group.append(
                        InputMediaPhoto(media=item.file_id, caption=caption, parse_mode=parse_mode)
                    )
                elif item.media_type == "video":
                    media_group.append(
                        InputMediaVideo(media=item.file_id, caption=caption, parse_mode=parse_mode)
                    )
                else:
                    media_group.append(
                        InputMediaDocument(
                            media=item.file_id,
                            caption=caption,
                            parse_mode=parse_mode,
                        )
                    )
            sent_list = await bot.send_media_group(**common, media=media_group)
            if len(sent_list) != len(media_group):
                raise RuntimeError("Telegram returned an incomplete media-group response")
            return [int(msg.message_id) for msg in sent_list]

        item = draft.media[0]
        caption_kwargs: dict[str, Any] = {"reply_markup": markup}
        if draft.text_html:
            caption_kwargs["caption"] = draft.text_html
            caption_kwargs["parse_mode"] = "HTML"

        if item.media_type == "photo":
            sent = await bot.send_photo(**common, photo=item.file_id, **caption_kwargs)
        elif item.media_type == "video":
            sent = await bot.send_video(**common, video=item.file_id, **caption_kwargs)
        else:
            sent = await bot.send_document(**common, document=item.file_id, **caption_kwargs)
        return [int(sent.message_id)]

    @staticmethod
    async def _resolve_bot_id(bot: Any) -> int:
        me = await bot.get_me()
        bot_id = getattr(me, "id", None)
        if isinstance(bot_id, bool) or not isinstance(bot_id, int) or bot_id <= 0:
            raise ValidationError("شناسه ربات از Bot API قابل احراز نیست.")
        return bot_id

    @staticmethod
    async def _revalidate_destination(
        bot: Any,
        bot_id: int,
        dest: Destination,
    ) -> tuple[int, int | None, str, str, str | None, bool]:
        """Re-check live Telegram chat/member/topic permissions before any send."""
        chat = await bot.get_chat(dest.chat_id)
        member = await bot.get_chat_member(dest.chat_id, bot_id)

        actual_chat_id = getattr(chat, "id", None)
        if actual_chat_id != dest.chat_id:
            raise ValidationError("شناسه واقعی مقصد با رکورد ثبت‌شده تطابق ندارد.")

        chat_type = _enum_value(chat.type)
        if chat_type not in {
            ChatType.CHANNEL.value,
            ChatType.GROUP.value,
            ChatType.SUPERGROUP.value,
        }:
            raise ValidationError("نوع چت مقصد برای انتشار مجاز نیست.")

        if dest.chat_type != chat_type:
            raise ValidationError("نوع مقصد در تلگرام با نوع ثبت‌شده هم‌خوانی ندارد.")

        member_status = _enum_value(member.status)
        if member_status not in {
            ChatMemberStatus.CREATOR.value,
            ChatMemberStatus.ADMINISTRATOR.value,
        }:
            raise ValidationError("ربات دیگر در این مقصد دسترسی Administrator ندارد.")

        if (
            chat_type == ChatType.CHANNEL.value
            and member_status == ChatMemberStatus.ADMINISTRATOR.value
            and not bool(getattr(member, "can_post_messages", False))
        ):
            raise ValidationError("ربات ادمین کانال است اما مجوز can_post_messages ندارد.")

        if (
            chat_type in {ChatType.GROUP.value, ChatType.SUPERGROUP.value}
            and getattr(member, "can_send_messages", None) is False
        ):
            raise ValidationError("ربات مجوز ارسال پیام در این گروه را ندارد.")

        is_forum = bool(getattr(chat, "is_forum", False))
        thread_id = dest.message_thread_id
        if thread_id is not None and (
            thread_id <= 0 or chat_type != ChatType.SUPERGROUP.value or not is_forum
        ):
            raise ValidationError("Topic ثبت‌شده در مقصد دیگر معتبر یا Forum فعال نیست.")

        raw_title = (
            getattr(chat, "title", None)
            or getattr(chat, "username", None)
            or str(actual_chat_id)
        )
        title = raw_title[:255]
        username = getattr(chat, "username", None)
        return (
            actual_chat_id,
            thread_id,
            chat_type,
            title,
            username[:64] if username else None,
            is_forum,
        )

    async def preview_in_private_chat(
        self,
        bot: Any,
        *,
        actor: UserIdentity,
        private_chat_id: int,
        draft_id: int,
    ) -> list[int]:
        if private_chat_id <= 0 or private_chat_id != actor.telegram_user_id:
            raise ValidationError("پیش‌نمایش فقط در گفت‌وگوی خصوصی خودت مجاز است.")
        async with self._sessions() as session:
            draft_row = await session.scalar(MessageStudioService._draft_query(actor, draft_id))
            if draft_row is None:
                raise ValidationError("پیش‌نویس پیدا نشد یا دسترسی به آن مجاز نیست.")
            draft = MessageStudioService._to_draft_info(draft_row)
        self.validate_draft_for_publish(draft)
        try:
            return await self._send_to_chat(
                bot,
                chat_id=private_chat_id,
                message_thread_id=None,
                draft=draft,
            )
        except TelegramAPIError as exc:
            raise ValidationError(_friendly_telegram_error(exc)) from exc

    @staticmethod
    async def _validate_existing_batch(
        session: Any,
        existing: PublishBatch,
        *,
        actor: UserIdentity,
        draft_id: int,
        ordered_dest_ids: list[int],
    ) -> None:
        if existing.draft_id != draft_id:
            raise ValidationError("این کلید انتشار متعلق به پیش‌نویس دیگری است.")
        if existing.created_by_user_id != actor.id and actor.role != UserRole.OWNER:
            raise ValidationError("دسترسی به این دسته انتشار مجاز نیست.")
        existing_dest_ids = set(
            (
                await session.scalars(
                    select(PublishAttempt.destination_id).where(
                        PublishAttempt.batch_id == existing.id
                    )
                )
            ).all()
        )
        if existing_dest_ids != set(ordered_dest_ids):
            raise ValidationError(
                "کلید انتشار قبلاً با مجموعه مقصدهای متفاوت استفاده شده است."
            )

    async def _create_or_load_batch(
        self,
        *,
        actor: UserIdentity,
        draft_id: int,
        ordered_dest_ids: list[int],
        batch_key: str,
    ) -> tuple[PublishBatch, DraftInfo, list[Destination], bool]:
        if (
            not isinstance(batch_key, str)
            or not 16 <= len(batch_key) <= 96
            or re.fullmatch(r"[A-Za-z0-9_-]+", batch_key) is None
        ):
            raise ValidationError("کلید دسته انتشار نامعتبر است.")

        async with self._sessions.begin() as session:
            draft_row = await session.scalar(MessageStudioService._draft_query(actor, draft_id))
            if draft_row is None:
                raise ValidationError("پیش‌نویس پیدا نشد یا دسترسی به آن مجاز نیست.")
            draft = MessageStudioService._to_draft_info(draft_row)

            # Check replay BEFORE validating current destination active flags so an
            # idempotent replay still returns the persisted outcome even if a target
            # was deactivated later.
            existing = await session.scalar(
                select(PublishBatch).where(PublishBatch.batch_key == batch_key)
            )
            if existing is not None:
                await self._validate_existing_batch(
                    session,
                    existing,
                    actor=actor,
                    draft_id=draft.id,
                    ordered_dest_ids=ordered_dest_ids,
                )
                return existing, draft, [], False

            self.validate_draft_for_publish(draft)

            dest_rows = list(
                (
                    await session.scalars(
                        select(Destination).where(Destination.id.in_(ordered_dest_ids))
                    )
                ).all()
            )
            by_id = {dest.id: dest for dest in dest_rows}
            for dest_id in ordered_dest_ids:
                dest = by_id.get(dest_id)
                if dest is None:
                    raise ValidationError(f"مقصد #{dest_id} در پایگاه داده پیدا نشد.")
                if not dest.is_active:
                    raise ValidationError(f"مقصد «{dest.title}» غیرفعال است.")

            has_webapp_button = any(
                button.kind == ButtonKind.WEBAPP
                for row in draft.buttons
                for button in row
            )
            if has_webapp_button and any(
                dest.chat_type != ChatType.PRIVATE.value for dest in by_id.values()
            ):
                raise ValidationError(
                    "دکمه WebApp فقط در گفت‌وگوی خصوصی کاربر با ربات قابل استفاده است؛ "
                    "برای انتشار در کانال یا گروه آن را حذف کن."
                )

            insert_values = {
                "batch_key": batch_key,
                "draft_id": draft.id,
                "created_by_user_id": actor.id,
                "status": PublishBatchStatus.RUNNING.value,
            }
            if self._dialect == "sqlite":
                stmt = sqlite_insert(PublishBatch).values(**insert_values)
            else:
                stmt = postgres_insert(PublishBatch).values(**insert_values)
            stmt = stmt.on_conflict_do_nothing(index_elements=[PublishBatch.batch_key]).returning(
                PublishBatch.id
            )
            inserted_id = await session.scalar(stmt)

            if inserted_id is None:
                existing = await session.scalar(
                    select(PublishBatch).where(PublishBatch.batch_key == batch_key)
                )
                if existing is None:
                    raise ValidationError("خطا در بازیابی وضعیت دسته انتشار.")
                await self._validate_existing_batch(
                    session,
                    existing,
                    actor=actor,
                    draft_id=draft.id,
                    ordered_dest_ids=ordered_dest_ids,
                )
                return existing, draft, [], False

            batch = await session.get(PublishBatch, inserted_id)
            if batch is None:
                raise ValidationError("خطا در ایجاد دسته انتشار.")
            for dest_id in ordered_dest_ids:
                session.add(
                    PublishAttempt(
                        batch_id=batch.id,
                        destination_id=dest_id,
                        status=PublishAttemptStatus.PENDING.value,
                        telegram_message_ids_json=[],
                    )
                )
            await session.flush()
            return batch, draft, [by_id[did] for did in ordered_dest_ids], True

    async def _load_batch_result(
        self,
        batch_id: int,
        *,
        replayed: bool,
    ) -> PublishBatchResult:
        async with self._sessions() as session:
            batch = await session.get(PublishBatch, batch_id)
            if batch is None:
                raise ValidationError("دسته انتشار پیدا نشد.")
            rows = (
                await session.execute(
                    select(PublishAttempt, Destination.title)
                    .join(Destination, Destination.id == PublishAttempt.destination_id)
                    .where(PublishAttempt.batch_id == batch_id)
                    .order_by(PublishAttempt.id)
                )
            ).all()
            attempts = [
                PublishAttemptResult(
                    destination_id=attempt.destination_id,
                    title=title,
                    status=PublishAttemptStatus(attempt.status),
                    telegram_message_id=attempt.telegram_message_id,
                    telegram_message_ids=tuple(attempt.telegram_message_ids_json or ()),
                    error=attempt.error_message,
                )
                for attempt, title in rows
            ]
            return PublishBatchResult(
                batch_id=batch.id,
                batch_key=batch.batch_key,
                status=PublishBatchStatus(batch.status),
                replayed=replayed,
                attempts=attempts,
            )

    async def _mark_attempt(
        self,
        batch_id: int,
        destination_id: int,
        *,
        status: PublishAttemptStatus,
        message_ids: list[int] | None = None,
        error_message: str | None = None,
    ) -> None:
        async with self._sessions.begin() as session:
            attempt = await session.scalar(
                select(PublishAttempt).where(
                    PublishAttempt.batch_id == batch_id,
                    PublishAttempt.destination_id == destination_id,
                )
            )
            if attempt is None:
                return
            attempt.status = status.value
            if message_ids is not None:
                attempt.telegram_message_ids_json = message_ids
                attempt.telegram_message_id = message_ids[0] if message_ids else None
            attempt.error_message = error_message[:500] if error_message else None

    async def _claim_for_sending(
        self,
        batch_id: int,
        destination_id: int,
    ) -> tuple[bool, str | None]:
        async with self._sessions.begin() as session:
            destination = await session.get(Destination, destination_id)
            if destination is None:
                return False, "مقصد پیش از ارسال از پایگاه داده حذف شده است."
            if not destination.is_active:
                return False, "مقصد پیش از ارسال غیرفعال شده است."

            result = await session.execute(
                update(PublishAttempt)
                .where(
                    PublishAttempt.batch_id == batch_id,
                    PublishAttempt.destination_id == destination_id,
                    PublishAttempt.status == PublishAttemptStatus.PENDING.value,
                )
                .values(status=PublishAttemptStatus.SENDING.value)
            )
            return (result.rowcount or 0) == 1, None

    async def _sync_destination_metadata(
        self,
        destination_id: int,
        *,
        chat_type: str,
        title: str,
        username: str | None,
        is_forum: bool,
    ) -> None:
        async with self._sessions.begin() as session:
            dest = await session.get(Destination, destination_id)
            if dest is None:
                return
            dest.chat_type = chat_type
            dest.title = title
            dest.username = username
            dest.is_forum = is_forum

    async def publish_draft(
        self,
        bot: Any,
        *,
        actor: UserIdentity,
        draft_id: int,
        destination_ids: list[int],
        batch_key: str,
    ) -> PublishBatchResult:
        if not destination_ids or any(
            isinstance(x, bool) or not isinstance(x, int) or x <= 0
            for x in destination_ids
        ):
            raise ValidationError("فهرست مقصدهای انتخابی نامعتبر است.")
        ordered_dest_ids = list(dict.fromkeys(destination_ids))

        batch, draft, destinations, created = await self._create_or_load_batch(
            actor=actor,
            draft_id=draft_id,
            ordered_dest_ids=ordered_dest_ids,
            batch_key=batch_key,
        )
        if not created:
            return await self._load_batch_result(batch.id, replayed=True)

        bot_id: int | None = None
        bot_lookup_error: str | None = None
        try:
            bot_id = await self._resolve_bot_id(bot)
        except Exception as exc:
            logger.warning(
                "Failed to resolve bot identity via get_me: error_type=%s",
                type(exc).__name__,
            )
            bot_lookup_error = (
                str(exc)
                if isinstance(exc, ValidationError)
                else _friendly_telegram_error(exc)
            )

        for dest in destinations:
            if bot_id is None:
                await self._mark_attempt(
                    batch.id,
                    dest.id,
                    status=PublishAttemptStatus.FAILED,
                    error_message=bot_lookup_error or "شناسه ربات قابل احراز نیست.",
                )
                continue

            try:
                (
                    actual_chat_id,
                    actual_thread_id,
                    chat_type,
                    title,
                    username,
                    is_forum,
                ) = await self._revalidate_destination(bot, bot_id, dest)
                if any(
                    button.kind == ButtonKind.WEBAPP
                    for row in draft.buttons
                    for button in row
                ) and chat_type != ChatType.PRIVATE.value:
                    raise ValidationError(
                        "دکمه WebApp فقط در گفت‌وگوی خصوصی کاربر با ربات قابل استفاده است؛ "
                        "برای انتشار در کانال یا گروه آن را حذف کن."
                    )
                await self._sync_destination_metadata(
                    dest.id,
                    chat_type=chat_type,
                    title=title,
                    username=username,
                    is_forum=is_forum,
                )
            except ValidationError as exc:
                await self._mark_attempt(
                    batch.id,
                    dest.id,
                    status=PublishAttemptStatus.FAILED,
                    error_message=str(exc),
                )
                continue
            except Exception as exc:
                logger.warning(
                    "Destination revalidation failed: destination_id=%s error_type=%s",
                    dest.id,
                    type(exc).__name__,
                )
                await self._mark_attempt(
                    batch.id,
                    dest.id,
                    status=PublishAttemptStatus.FAILED,
                    error_message=_friendly_telegram_error(exc),
                )
                continue

            claimed, claim_error = await self._claim_for_sending(batch.id, dest.id)
            if not claimed:
                if claim_error:
                    await self._mark_attempt(
                        batch.id,
                        dest.id,
                        status=PublishAttemptStatus.FAILED,
                        error_message=claim_error,
                    )
                continue

            try:
                message_ids = await self._send_to_chat(
                    bot,
                    chat_id=actual_chat_id,
                    message_thread_id=actual_thread_id,
                    draft=draft,
                )
            except (TelegramForbiddenError, TelegramBadRequest, TelegramRetryAfter) as exc:
                await self._mark_attempt(
                    batch.id,
                    dest.id,
                    status=PublishAttemptStatus.FAILED,
                    error_message=_friendly_telegram_error(exc),
                )
                continue
            except Exception as exc:
                logger.error(
                    "Ambiguous send outcome: batch_id=%s destination_id=%s error_type=%s",
                    batch.id,
                    dest.id,
                    type(exc).__name__,
                )
                await self._mark_attempt(
                    batch.id,
                    dest.id,
                    status=PublishAttemptStatus.UNKNOWN,
                    error_message=(
                        "نتیجه ارسال نامشخص است؛ ممکن است پیام در تلگرام ارسال شده باشد. "
                        "لطفاً پیش از ارسال مجدد دستی مقصد را بررسی کن."
                    ),
                )
                continue

            try:
                await self._mark_attempt(
                    batch.id,
                    dest.id,
                    status=PublishAttemptStatus.SENT,
                    message_ids=message_ids,
                )
            except Exception as exc:
                logger.error(
                    "Failed to persist SENT status after Telegram delivery for batch_id=%s dest=%s",
                    batch.id,
                    dest.id,
                    exc_info=exc,
                )
                try:
                    await self._mark_attempt(
                        batch.id,
                        dest.id,
                        status=PublishAttemptStatus.UNKNOWN,
                        error_message="خطا در ثبت وضعیت پس از ارسال؛ نیازمند بررسی دستی.",
                    )
                except Exception:
                    logger.error("Failed fallback UNKNOWN update for batch_id=%s", batch.id)

        await self._finalize_batch(batch.id, draft.id)
        return await self._load_batch_result(batch.id, replayed=False)

    async def recover_interrupted_sends(self) -> int:
        unknown_message = (
            "پردازش هنگام ارسال متوقف شده است؛ نتیجه ممکن است در تلگرام ثبت شده باشد. "
            "پیش از اقدام مجدد، مقصد را دستی بررسی کن."
        )
        pending_message = (
            "پردازش پیش از شروع ارسال به این مقصد متوقف شده است؛ برای تلاش مجدد "
            "یک اقدام انتشار جدید ایجاد کن."
        )
        async with self._sessions.begin() as session:
            batch_ids = list(
                (
                    await session.scalars(
                        select(PublishBatch.id).where(
                            PublishBatch.status == PublishBatchStatus.RUNNING.value
                        )
                    )
                ).all()
            )
            if not batch_ids:
                return 0

            await session.execute(
                update(PublishAttempt)
                .where(
                    PublishAttempt.batch_id.in_(batch_ids),
                    PublishAttempt.status == PublishAttemptStatus.SENDING.value,
                )
                .values(
                    status=PublishAttemptStatus.UNKNOWN.value,
                    error_message=unknown_message,
                )
            )
            await session.execute(
                update(PublishAttempt)
                .where(
                    PublishAttempt.batch_id.in_(batch_ids),
                    PublishAttempt.status == PublishAttemptStatus.PENDING.value,
                )
                .values(
                    status=PublishAttemptStatus.FAILED.value,
                    error_message=pending_message,
                )
            )

            for batch_id in batch_ids:
                batch = await session.get(PublishBatch, batch_id)
                if batch is None:
                    continue
                attempts = list(
                    (
                        await session.scalars(
                            select(PublishAttempt).where(
                                PublishAttempt.batch_id == batch_id
                            )
                        )
                    ).all()
                )
                statuses = {PublishAttemptStatus(item.status) for item in attempts}
                if (
                    PublishAttemptStatus.UNKNOWN in statuses
                    or PublishAttemptStatus.SENDING in statuses
                ):
                    batch.status = PublishBatchStatus.REQUIRES_ATTENTION.value
                elif statuses == {PublishAttemptStatus.SENT}:
                    batch.status = PublishBatchStatus.COMPLETED.value
                elif PublishAttemptStatus.SENT in statuses:
                    batch.status = PublishBatchStatus.PARTIAL.value
                else:
                    batch.status = PublishBatchStatus.FAILED.value
                if PublishAttemptStatus.SENT in statuses:
                    draft = await session.get(MessageDraft, batch.draft_id)
                    if draft is not None and draft.status != DraftStatus.ARCHIVED.value:
                        draft.status = DraftStatus.PUBLISHED.value
            return len(batch_ids)

    async def _finalize_batch(self, batch_id: int, draft_id: int) -> None:
        async with self._sessions.begin() as session:
            attempts = list(
                (
                    await session.scalars(
                        select(PublishAttempt).where(PublishAttempt.batch_id == batch_id)
                    )
                ).all()
            )
            statuses = {PublishAttemptStatus(a.status) for a in attempts}
            if PublishAttemptStatus.UNKNOWN in statuses or PublishAttemptStatus.SENDING in statuses:
                final_status = PublishBatchStatus.REQUIRES_ATTENTION
            elif statuses == {PublishAttemptStatus.SENT}:
                final_status = PublishBatchStatus.COMPLETED
            elif PublishAttemptStatus.SENT in statuses:
                final_status = PublishBatchStatus.PARTIAL
            else:
                final_status = PublishBatchStatus.FAILED

            batch = await session.get(PublishBatch, batch_id)
            if batch is not None:
                batch.status = final_status.value
            if PublishAttemptStatus.SENT in statuses:
                draft = await session.get(MessageDraft, draft_id)
                if draft is not None and draft.status != DraftStatus.ARCHIVED.value:
                    draft.status = DraftStatus.PUBLISHED.value
