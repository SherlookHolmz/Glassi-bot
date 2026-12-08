from __future__ import annotations

from dataclasses import dataclass
import logging

from sqlalchemy import exists, func, select
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.db.models.message_draft import (
    ContentType,
    DraftStatus,
    MessageDraft,
    MessageTemplate,
    TemplateKind,
)
from app.db.models.user_account import UserAccount, UserRole
from app.services.studio_validation import (
    MAX_ALBUM_ITEMS,
    ButtonSpec,
    MediaItemSpec,
    ValidationError,
    decode_stored_buttons,
    decode_stored_media,
    parse_buttons_input,
    validate_telegram_html,
)
from app.services.users import UserIdentity

logger = logging.getLogger(__name__)

MAX_TEMPLATES_PER_ACTOR = 25
MAX_TITLE_LENGTH = 120


@dataclass(frozen=True, slots=True)
class DraftInfo:
    id: int
    created_by_user_id: int
    title: str
    template_kind: TemplateKind
    content_type: ContentType
    text_html: str | None
    buttons: list[list[ButtonSpec]]
    media: list[MediaItemSpec]
    disable_notification: bool
    status: DraftStatus
    is_corrupt: bool = False


@dataclass(frozen=True, slots=True)
class TemplateInfo:
    id: int
    created_by_user_id: int
    title: str
    template_kind: TemplateKind
    text_html: str | None
    buttons: list[list[ButtonSpec]]
    media: list[MediaItemSpec]
    is_corrupt: bool = False


STARTER_TEMPLATES: dict[TemplateKind, tuple[str, str, list[list[dict[str, str]]]]] = {
    TemplateKind.AD: (
        "قالب تبلیغاتی",
        "✨ <b>پیشنهاد ویژه</b>\n\n"
        "توضیح کوتاه درباره محصول یا خدمت شما.\n\n"
        "👇 برای اطلاعات بیشتر کلیک کنید:",
        [
            [
                {
                    "text": "اطلاعات بیشتر",
                    "kind": "url",
                    "target": "https://example.com",
                    "color": "blue",
                }
            ]
        ],
    ),
    TemplateKind.ANNOUNCEMENT: (
        "قالب اطلاعیه",
        "📢 <b>اطلاعیه مهم</b>\n\nمتن اطلاعیه را اینجا بنویسید.",
        [],
    ),
    TemplateKind.DISCOUNT: (
        "قالب تخفیف",
        "🔥 <b>تخفیف محدود</b>\n\nفرصت استفاده از تخفیف ویژه تا پایان امروز.",
        [],
    ),
    TemplateKind.PRODUCT: (
        "معرفی محصول",
        "🛍 <b>معرفی محصول جدید</b>\n\n• ویژگی اول\n• ویژگی دوم",
        [],
    ),
    TemplateKind.GIVEAWAY: (
        "قالب قرعه‌کشی",
        "🎁 <b>قرعه‌کشی ویژه</b>\n\nشرایط شرکت در قرعه‌کشی را اینجا بنویسید.",
        [],
    ),
}


class MessageStudioService:
    """Draft and personal template service with DB-enforced per-actor ownership policy.

    Access policy:
    - Active OWNER can access, modify, archive, preview, and publish all non-archived
      drafts and all saved templates.
    - Active ADMIN can access, modify, archive, preview, and publish only drafts and
      templates where created_by_user_id == actor.id.
    - Deactivated accounts (OWNER or ADMIN), nonexistent records, and unauthorized records
      all fail closed with the same controlled response.
    """

    def __init__(self, sessions: async_sessionmaker) -> None:
        self._sessions = sessions

    @staticmethod
    def _actor_clause(actor: UserIdentity):
        return exists(
            select(UserAccount.id).where(
                UserAccount.id == actor.id,
                UserAccount.telegram_user_id == actor.telegram_user_id,
                UserAccount.is_active.is_(True),
                UserAccount.role == actor.role.value,
            )
        )

    @classmethod
    def _draft_query(cls, actor: UserIdentity, draft_id: int):
        stmt = select(MessageDraft).where(
            MessageDraft.id == draft_id,
            MessageDraft.status != DraftStatus.ARCHIVED.value,
            cls._actor_clause(actor),
        )
        if actor.role != UserRole.OWNER:
            stmt = stmt.where(MessageDraft.created_by_user_id == actor.id)
        return stmt

    @classmethod
    def _template_query(cls, actor: UserIdentity, template_id: int):
        stmt = select(MessageTemplate).where(
            MessageTemplate.id == template_id,
            cls._actor_clause(actor),
        )
        if actor.role != UserRole.OWNER:
            stmt = stmt.where(MessageTemplate.created_by_user_id == actor.id)
        return stmt

    @staticmethod
    def _validate_title(raw_title: str) -> str:
        if not isinstance(raw_title, str):
            raise ValidationError("عنوان باید متن باشد.")
        clean = raw_title.strip()
        if not clean:
            raise ValidationError("عنوان نمی‌تواند خالی باشد.")
        if len(clean) > MAX_TITLE_LENGTH:
            raise ValidationError(f"عنوان نباید بیش از {MAX_TITLE_LENGTH} کاراکتر باشد.")
        return clean

    async def create_draft(
        self,
        actor: UserIdentity,
        *,
        title: str = "پیش‌نویس جدید",
        template_kind: TemplateKind = TemplateKind.NONE,
    ) -> DraftInfo:
        if template_kind == TemplateKind.CUSTOM:
            raise ValidationError("برای قالب شخصی از فهرست قالب‌های ذخیره‌شده استفاده کن.")
        clean_title = self._validate_title(title)
        text_html: str | None = None
        buttons_json: list[list[dict[str, str]]] = []
        if template_kind in STARTER_TEMPLATES:
            tpl_title, text_html, buttons_json = STARTER_TEMPLATES[template_kind]
            if clean_title == "پیش‌نویس جدید":
                clean_title = tpl_title

        async with self._sessions.begin() as session:
            active_actor = await session.scalar(
                select(UserAccount.id).where(self._actor_clause(actor))
            )
            if active_actor is None:
                raise ValidationError("حساب کاربری فعال یا نقش فعلی قابل احراز نیست.")
            draft = MessageDraft(
                created_by_user_id=actor.id,
                title=clean_title,
                template_kind=template_kind.value,
                content_type=ContentType.TEXT.value,
                text_html=text_html,
                buttons_json=buttons_json,
                media_json=[],
            )
            session.add(draft)
            await session.flush()
            return self._to_draft_info(draft)

    async def get_draft(self, actor: UserIdentity, draft_id: int) -> DraftInfo | None:
        async with self._sessions() as session:
            draft = await session.scalar(self._draft_query(actor, draft_id))
            if draft is None:
                return None
            try:
                return self._to_draft_info(draft)
            except (ValidationError, ValueError, TypeError):
                logger.warning("Unreadable draft data: draft_id=%s", draft.id)
                return None

    async def list_drafts(self, actor: UserIdentity, *, limit: int = 15) -> list[DraftInfo]:
        async with self._sessions() as session:
            stmt = select(MessageDraft).where(
                MessageDraft.status != DraftStatus.ARCHIVED.value,
                self._actor_clause(actor),
            )
            if actor.role != UserRole.OWNER:
                stmt = stmt.where(MessageDraft.created_by_user_id == actor.id)
            rows = (
                await session.scalars(
                    stmt.order_by(MessageDraft.updated_at.desc(), MessageDraft.id.desc()).limit(
                        limit
                    )
                )
            ).all()
            results: list[DraftInfo] = []
            for row in rows:
                try:
                    results.append(self._to_draft_info(row))
                except (ValidationError, ValueError, TypeError) as exc:
                    logger.warning("Unreadable draft data: draft_id=%s error=%s", row.id, exc)
                    results.append(
                        DraftInfo(
                            id=row.id,
                            created_by_user_id=row.created_by_user_id,
                            title=str(row.title or "پیش‌نویس با داده خراب")[:120],
                            template_kind=TemplateKind.NONE,
                            content_type=ContentType.TEXT,
                            text_html=None,
                            buttons=[],
                            media=[],
                            disable_notification=False,
                            status=(
                                DraftStatus(row.status)
                                if row.status in {item.value for item in DraftStatus}
                                else DraftStatus.DRAFT
                            ),
                            is_corrupt=True,
                        )
                    )
            return results

    async def rename_draft(
        self,
        actor: UserIdentity,
        draft_id: int,
        raw_title: str,
    ) -> DraftInfo:
        clean = self._validate_title(raw_title)
        async with self._sessions.begin() as session:
            draft = await session.scalar(self._draft_query(actor, draft_id))
            if draft is None:
                raise ValidationError("پیش‌نویس پیدا نشد یا دسترسی به آن مجاز نیست.")
            draft.title = clean
            await session.flush()
            return self._to_draft_info(draft)

    async def archive_draft(self, actor: UserIdentity, draft_id: int) -> bool:
        async with self._sessions.begin() as session:
            draft = await session.scalar(self._draft_query(actor, draft_id))
            if draft is None:
                return False
            draft.status = DraftStatus.ARCHIVED.value
            return True

    async def set_text(self, actor: UserIdentity, draft_id: int, raw_html: str) -> DraftInfo:
        if not isinstance(raw_html, str):
            raise ValidationError("متن پیام باید رشته باشد.")
        async with self._sessions.begin() as session:
            draft = await session.scalar(self._draft_query(actor, draft_id))
            if draft is None:
                raise ValidationError("پیش‌نویس پیدا نشد یا دسترسی به آن مجاز نیست.")
            media = decode_stored_media(draft.media_json)
            if raw_html.strip() or not media:
                sanitized = validate_telegram_html(raw_html, is_caption=bool(media))
                draft.text_html = sanitized.html
            else:
                draft.text_html = None
            await session.flush()
            return self._to_draft_info(draft)

    async def set_buttons_from_text(
        self,
        actor: UserIdentity,
        draft_id: int,
        raw_text: str,
    ) -> DraftInfo:
        rows = parse_buttons_input(raw_text)
        async with self._sessions.begin() as session:
            draft = await session.scalar(self._draft_query(actor, draft_id))
            if draft is None:
                raise ValidationError("پیش‌نویس پیدا نشد یا دسترسی به آن مجاز نیست.")
            if draft.content_type == ContentType.ALBUM.value:
                raise ValidationError(
                    "در Telegram Bot API، پیام آلبوم (MediaGroup) امکان اتصال دکمه Inline ندارد."
                )
            draft.buttons_json = [[btn.to_dict() for btn in row] for row in rows]
            await session.flush()
            return self._to_draft_info(draft)

    async def clear_buttons(self, actor: UserIdentity, draft_id: int) -> DraftInfo:
        async with self._sessions.begin() as session:
            draft = await session.scalar(self._draft_query(actor, draft_id))
            if draft is None:
                raise ValidationError("پیش‌نویس پیدا نشد یا دسترسی به آن مجاز نیست.")
            draft.buttons_json = []
            await session.flush()
            return self._to_draft_info(draft)

    async def delete_button_row(
        self,
        actor: UserIdentity,
        draft_id: int,
        row_index: int,
    ) -> DraftInfo:
        async with self._sessions.begin() as session:
            draft = await session.scalar(self._draft_query(actor, draft_id))
            if draft is None:
                raise ValidationError("پیش‌نویس پیدا نشد یا دسترسی به آن مجاز نیست.")
            buttons = decode_stored_buttons(draft.buttons_json)
            if not 0 <= row_index < len(buttons):
                raise ValidationError("ردیف دکمه پیدا نشد.")
            buttons.pop(row_index)
            draft.buttons_json = [[btn.to_dict() for btn in row] for row in buttons]
            await session.flush()
            return self._to_draft_info(draft)

    async def move_button_row(
        self,
        actor: UserIdentity,
        draft_id: int,
        row_index: int,
        direction: int,
    ) -> DraftInfo:
        if direction not in {-1, 1}:
            raise ValidationError("جهت جابجایی ردیف نامعتبر است.")
        target_index = row_index + direction
        async with self._sessions.begin() as session:
            draft = await session.scalar(self._draft_query(actor, draft_id))
            if draft is None:
                raise ValidationError("پیش‌نویس پیدا نشد یا دسترسی به آن مجاز نیست.")
            buttons = decode_stored_buttons(draft.buttons_json)
            if not (0 <= row_index < len(buttons) and 0 <= target_index < len(buttons)):
                return self._to_draft_info(draft)
            buttons[row_index], buttons[target_index] = buttons[target_index], buttons[row_index]
            draft.buttons_json = [[btn.to_dict() for btn in row] for row in buttons]
            await session.flush()
            return self._to_draft_info(draft)

    async def add_media_item(
        self,
        actor: UserIdentity,
        draft_id: int,
        item: MediaItemSpec,
    ) -> DraftInfo:
        if item.media_type not in {"photo", "video", "document"}:
            raise ValidationError("نوع رسانه پشتیبانی نمی‌شود.")
        if not item.file_id.strip():
            raise ValidationError("شناسه فایل رسانه معتبر نیست.")
        async with self._sessions.begin() as session:
            draft = await session.scalar(self._draft_query(actor, draft_id))
            if draft is None:
                raise ValidationError("پیش‌نویس پیدا نشد یا دسترسی به آن مجاز نیست.")
            if draft.text_html:
                validate_telegram_html(draft.text_html, is_caption=True)
            media = decode_stored_media(draft.media_json)
            buttons = decode_stored_buttons(draft.buttons_json)
            if not media:
                media = [item]
                draft.content_type = item.media_type
            else:
                if len(media) >= MAX_ALBUM_ITEMS:
                    raise ValidationError(f"حداکثر {MAX_ALBUM_ITEMS} آیتم در یک آلبوم مجاز است.")
                existing_types = {entry.media_type for entry in media}
                incoming_types = existing_types | {item.media_type}
                if "document" in incoming_types and incoming_types != {"document"}:
                    raise ValidationError(
                        "آلبوم اسناد فقط می‌تواند شامل سند باشد؛ سند را با عکس یا ویدئو ترکیب نکن."
                    )
                if buttons:
                    raise ValidationError(
                        "برای ساخت آلبوم ابتدا دکمه‌های Inline را پاک کن؛ "
                        "آلبوم در تلگرام دکمه شیشه‌ای نمی‌پذیرد."
                    )
                media.append(item)
                draft.content_type = ContentType.ALBUM.value
            draft.media_json = [entry.to_dict() for entry in media]
            await session.flush()
            return self._to_draft_info(draft)

    async def clear_media(self, actor: UserIdentity, draft_id: int) -> DraftInfo:
        async with self._sessions.begin() as session:
            draft = await session.scalar(self._draft_query(actor, draft_id))
            if draft is None:
                raise ValidationError("پیش‌نویس پیدا نشد یا دسترسی به آن مجاز نیست.")
            draft.media_json = []
            draft.content_type = ContentType.TEXT.value
            await session.flush()
            return self._to_draft_info(draft)

    async def toggle_silent(self, actor: UserIdentity, draft_id: int) -> DraftInfo:
        async with self._sessions.begin() as session:
            draft = await session.scalar(self._draft_query(actor, draft_id))
            if draft is None:
                raise ValidationError("پیش‌نویس پیدا نشد یا دسترسی به آن مجاز نیست.")
            draft.disable_notification = not draft.disable_notification
            await session.flush()
            return self._to_draft_info(draft)

    async def create_template_from_draft(
        self,
        actor: UserIdentity,
        draft_id: int,
        *,
        title: str | None = None,
    ) -> TemplateInfo:
        async with self._sessions.begin() as session:
            account = await session.scalar(
                select(UserAccount)
                .where(
                    UserAccount.id == actor.id,
                    UserAccount.telegram_user_id == actor.telegram_user_id,
                    UserAccount.is_active.is_(True),
                    UserAccount.role == actor.role.value,
                )
                .with_for_update()
            )
            if account is None:
                raise ValidationError("حساب کاربری فعال نیست.")
            existing_count = await session.scalar(
                select(func.count(MessageTemplate.id)).where(
                    MessageTemplate.created_by_user_id == actor.id
                )
            )
            if (existing_count or 0) >= MAX_TEMPLATES_PER_ACTOR:
                raise ValidationError(
                    f"سقف تعداد قالب‌های شخصی ({MAX_TEMPLATES_PER_ACTOR}) پر شده است."
                )
            draft = await session.scalar(self._draft_query(actor, draft_id))
            if draft is None:
                raise ValidationError("پیش‌نویس پیدا نشد یا دسترسی به آن مجاز نیست.")

            buttons = decode_stored_buttons(draft.buttons_json)
            media = decode_stored_media(draft.media_json)
            if not draft.text_html and not buttons and not media:
                raise ValidationError(
                    "برای ذخیره قالب، پیش‌نویس باید حداقل متن، دکمه یا رسانه داشته باشد."
                )
            sanitized_html = (
                validate_telegram_html(draft.text_html, is_caption=bool(media)).html
                if draft.text_html
                else None
            )
            tpl_title = self._validate_title(title if title is not None else draft.title)
            tpl_kind = (
                TemplateKind.CUSTOM.value
                if draft.template_kind == TemplateKind.NONE.value
                else draft.template_kind
            )
            template = MessageTemplate(
                created_by_user_id=actor.id,
                title=tpl_title,
                template_kind=tpl_kind,
                text_html=sanitized_html,
                buttons_json=[[btn.to_dict() for btn in row] for row in buttons],
                media_json=[item.to_dict() for item in media],
            )
            session.add(template)
            await session.flush()
            return self._to_template_info(template)

    async def list_templates(
        self,
        actor: UserIdentity,
        *,
        limit: int = MAX_TEMPLATES_PER_ACTOR,
    ) -> list[TemplateInfo]:
        async with self._sessions() as session:
            stmt = select(MessageTemplate).where(self._actor_clause(actor))
            if actor.role != UserRole.OWNER:
                stmt = stmt.where(MessageTemplate.created_by_user_id == actor.id)
            rows = (
                await session.scalars(
                    stmt.order_by(
                        MessageTemplate.updated_at.desc(), MessageTemplate.id.desc()
                    ).limit(limit)
                )
            ).all()
            results: list[TemplateInfo] = []
            for row in rows:
                try:
                    results.append(self._to_template_info(row))
                except (ValidationError, ValueError, TypeError) as exc:
                    logger.warning("Unreadable template data: template_id=%s error=%s", row.id, exc)
                    results.append(
                        TemplateInfo(
                            id=row.id,
                            created_by_user_id=row.created_by_user_id,
                            title=str(row.title or "قالب با داده خراب")[:120],
                            template_kind=TemplateKind.CUSTOM,
                            text_html=None,
                            buttons=[],
                            media=[],
                            is_corrupt=True,
                        )
                    )
            return results

    async def get_template(self, actor: UserIdentity, template_id: int) -> TemplateInfo | None:
        async with self._sessions() as session:
            template = await session.scalar(self._template_query(actor, template_id))
            if template is None:
                return None
            try:
                return self._to_template_info(template)
            except (ValidationError, ValueError, TypeError):
                logger.warning("Unreadable template data: template_id=%s", template.id)
                return None

    async def update_template(
        self,
        actor: UserIdentity,
        template_id: int,
        *,
        title: str | None = None,
        raw_html: str | None = None,
        raw_buttons_text: str | None = None,
    ) -> TemplateInfo:
        async with self._sessions.begin() as session:
            template = await session.scalar(self._template_query(actor, template_id))
            if template is None:
                raise ValidationError("قالب پیدا نشد یا دسترسی به آن مجاز نیست.")
            if title is not None:
                template.title = self._validate_title(title)
            media = decode_stored_media(template.media_json)
            if raw_html is not None:
                if not isinstance(raw_html, str):
                    raise ValidationError("متن قالب باید رشته باشد.")
                template.text_html = (
                    validate_telegram_html(raw_html, is_caption=bool(media)).html
                    if raw_html.strip()
                    else None
                )
            if raw_buttons_text is not None:
                if not isinstance(raw_buttons_text, str):
                    raise ValidationError("متن دکمه‌های قالب باید رشته باشد.")
                rows = parse_buttons_input(raw_buttons_text) if raw_buttons_text.strip() else []
                if len(media) > 1 and rows:
                    raise ValidationError("قالب آلبوم نمی‌تواند دکمه Inline داشته باشد.")
                template.buttons_json = [[btn.to_dict() for btn in row] for row in rows]
            if not template.text_html and not template.buttons_json and not media:
                raise ValidationError("قالب باید حداقل متن، دکمه یا رسانه داشته باشد.")
            await session.flush()
            return self._to_template_info(template)

    async def delete_template(self, actor: UserIdentity, template_id: int) -> bool:
        async with self._sessions.begin() as session:
            template = await session.scalar(self._template_query(actor, template_id))
            if template is None:
                return False
            await session.delete(template)
            return True

    async def apply_template_to_draft(
        self,
        actor: UserIdentity,
        draft_id: int,
        template_id: int,
    ) -> DraftInfo:
        async with self._sessions.begin() as session:
            draft = await session.scalar(self._draft_query(actor, draft_id))
            if draft is None:
                raise ValidationError("پیش‌نویس پیدا نشد یا دسترسی به آن مجاز نیست.")
            template = await session.scalar(self._template_query(actor, template_id))
            if template is None:
                raise ValidationError("قالب پیدا نشد یا دسترسی به آن مجاز نیست.")

            buttons = decode_stored_buttons(template.buttons_json)
            media = decode_stored_media(template.media_json)
            content_type = (
                ContentType.ALBUM
                if len(media) > 1
                else ContentType(media[0].media_type)
                if media
                else ContentType.TEXT
            )
            if content_type == ContentType.ALBUM and buttons:
                raise ValidationError(
                    "قالب دارای دکمه Inline است و روی پیش‌نویس آلبوم اعمال نمی‌شود."
                )
            sanitized_html = (
                validate_telegram_html(template.text_html, is_caption=bool(media)).html
                if template.text_html
                else None
            )
            draft.text_html = sanitized_html
            draft.buttons_json = [[btn.to_dict() for btn in row] for row in buttons]
            draft.media_json = [item.to_dict() for item in media]
            draft.content_type = content_type.value
            draft.template_kind = template.template_kind
            await session.flush()
            return self._to_draft_info(draft)

    @staticmethod
    def _to_draft_info(draft: MessageDraft) -> DraftInfo:
        return DraftInfo(
            id=draft.id,
            created_by_user_id=draft.created_by_user_id,
            title=draft.title,
            template_kind=TemplateKind(draft.template_kind),
            content_type=ContentType(draft.content_type),
            text_html=draft.text_html,
            buttons=decode_stored_buttons(draft.buttons_json),
            media=decode_stored_media(draft.media_json),
            disable_notification=draft.disable_notification,
            status=DraftStatus(draft.status),
        )

    @staticmethod
    def _to_template_info(template: MessageTemplate) -> TemplateInfo:
        return TemplateInfo(
            id=template.id,
            created_by_user_id=template.created_by_user_id,
            title=template.title,
            template_kind=TemplateKind(template.template_kind),
            text_html=template.text_html,
            buttons=decode_stored_buttons(template.buttons_json),
            media=decode_stored_media(template.media_json),
        )
