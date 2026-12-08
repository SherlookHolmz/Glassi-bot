from __future__ import annotations

from datetime import UTC, datetime, timedelta
from html import escape
import logging
import re
import secrets
from urllib.parse import urlsplit

from aiogram import F, Router
from aiogram.exceptions import TelegramAPIError
from aiogram.filters import Command, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.types import BufferedInputFile, CallbackQuery, Message

from app.bot.keyboards.studio import (
    buttons_manager_keyboard,
    cancel_step_keyboard,
    cancel_template_step_keyboard,
    destination_picker_keyboard,
    draft_editor_keyboard,
    draft_content_keyboard,
    draft_options_keyboard,
    media_manager_keyboard,
    studio_entry_keyboard,
    template_detail_keyboard,
    templates_list_keyboard,
    quick_color_keyboard,
    quick_layout_keyboard,
    quick_confirm_keyboard,
)
from app.bot.states import MessageStudioStates
from app.db.models.message_draft import (
    PublishAttemptStatus,
    PublishBatchStatus,
    TemplateKind,
)
from app.services.destinations import DestinationService
from app.services.gemini import GeminiError, GeminiService
from app.services.publishing import PublishBatchResult, PublishingService
from app.services.scheduled_publishing import ScheduledPublishService
from app.services.studio import DraftInfo, MessageStudioService, TemplateInfo
from app.services.studio_validation import MediaItemSpec, ValidationError
from app.services.users import UserIdentity

logger = logging.getLogger(__name__)
router = Router(name="studio")
_HEX_TOKEN_RE = re.compile(r"^[0-9a-f]{16}$")


def _parse_positive_int(raw: str) -> int | None:
    if not raw.isdecimal():
        return None
    value = int(raw)
    return value if value > 0 else None


def _draft_summary(draft: DraftInfo) -> str:
    btn_count = sum(len(row) for row in draft.buttons)
    media_count = len(draft.media)
    text_preview = escape((draft.text_html or "— ثبت نشده —")[:180])
    return (
        f"<b>✨ استودیو پیام — پیش‌نویس #{draft.id}</b>\n"
        f"عنوان: <code>{escape(draft.title)}</code>\n"
        f"نوع محتوا: <code>{draft.content_type.value}</code> | رسانه: {media_count} | "
        f"دکمه‌ها: {btn_count} در {len(draft.buttons)} ردیف\n"
        f"پیش‌نمایش متن خام:\n<code>{text_preview}</code>\n\n"
        "<i>از «ویرایش متن و عکس» برای افزودن محتوا و دکمه لینک‌دار استفاده کن؛ "
        "بعد پیش‌نمایش را ببین و در صورت آماده‌بودن منتشر کن.</i>"
    )


def _template_summary(tpl: TemplateInfo) -> str:
    btn_count = sum(len(row) for row in tpl.buttons)
    preview = escape((tpl.text_html or "— ثبت نشده —")[:200])
    return (
        f"<b>📄 قالب شخصی #{tpl.id}</b>\n"
        f"عنوان: <code>{escape(tpl.title)}</code>\n"
        f"دکمه‌ها: {btn_count} در {len(tpl.buttons)} ردیف\n"
        f"متن:\n<code>{preview}</code>"
    )


def _format_batch_result(result: PublishBatchResult, *, max_utf16: int = 3900) -> str:
    header_map = {
        PublishBatchStatus.COMPLETED: "✅ <b>انتشار با موفقیت کامل انجام شد</b>",
        PublishBatchStatus.PARTIAL: "⚠️ <b>انتشار به‌صورت جزئی انجام شد</b>",
        PublishBatchStatus.FAILED: "❌ <b>انتشار در هیچ مقصدی موفق نبود</b>",
        PublishBatchStatus.REQUIRES_ATTENTION: (
            "⚠️ <b>انتشار نیازمند بررسی دستی است (وضعیت نامشخص)</b>"
        ),
        PublishBatchStatus.RUNNING: "⏳ <b>دسته انتشار در حال اجرا است</b>",
    }
    lines = [header_map[result.status]]
    if result.replayed:
        lines.append("<i>این درخواست تکراری بود؛ نتیجهٔ ذخیره‌شده بدون ارسال مجدد نمایش داده شد.</i>")

    included_attempts = 0
    for item in result.attempts:
        if item.status == PublishAttemptStatus.SENT:
            ids = ", ".join(str(value) for value in item.telegram_message_ids)
            displayed_ids = ids or str(item.telegram_message_id or "—")
            line = (
                f"✅ <code>{escape(item.title)}</code> "
                f"(message_id: <code>{escape(displayed_ids)}</code>)"
            )
        elif item.status == PublishAttemptStatus.UNKNOWN:
            line = (
                f"⚠️ <code>{escape(item.title)}</code>: "
                f"<code>{escape(item.error or 'وضعیت نامشخص')}</code>"
            )
        else:
            line = (
                f"❌ <code>{escape(item.title)}</code>: "
                f"<code>{escape(item.error or 'ناموفق')}</code>"
            )
        candidate = "\n".join([*lines, line])
        # Reserve room for a note when there are omitted destinations.
        if len(candidate.encode("utf-16-le")) // 2 > max_utf16 - 80:
            break
        lines.append(line)
        included_attempts += 1

    omitted_attempts = len(result.attempts) - included_attempts
    if omitted_attempts:
        lines.append(f"… {omitted_attempts} مقصد دیگر در این خلاصه نمایش داده نشد.")
    report = "\n".join(lines)
    # The reserve above keeps the final note within the configured UTF-16 budget.
    if len(report.encode("utf-16-le")) // 2 > max_utf16:
        raise ValueError("Publish report exceeded its Telegram UTF-16 limit")
    return report


async def _show_editor(
    target: Message | CallbackQuery,
    draft: DraftInfo,
    state: FSMContext,
) -> None:
    await state.set_state(MessageStudioStates.editing_hub)
    await state.update_data(
        draft_id=draft.id,
        selected_destinations=[],
        publish_batch_token=None,
    )
    text = _draft_summary(draft)
    markup = draft_editor_keyboard(draft)
    target_message = getattr(target, "message", None)
    if target_message is None:
        await target.answer(text, reply_markup=markup, parse_mode="HTML")
    else:
        await target_message.edit_text(text, reply_markup=markup, parse_mode="HTML")


async def _render_entry(
    target: Message | CallbackQuery,
    actor: UserIdentity,
    studio_service: MessageStudioService,
) -> None:
    drafts = await studio_service.list_drafts(actor)
    text = (
        "<b>✨ استودیو ساخت و مدیریت پیام</b>\n"
        "برای شروع «ساخت پیام جدید» را بزن. اگر قبلاً پیامی ساخته‌ای، "
        "از فهرست پایین همان را ادامه بده."
    )
    markup = studio_entry_keyboard(drafts)
    target_message = getattr(target, "message", None)
    if target_message is None:
        await target.answer(text, reply_markup=markup, parse_mode="HTML")
    else:
        await target_message.edit_text(text, reply_markup=markup, parse_mode="HTML")


@router.message(Command("studio"))
async def studio_command(
    message: Message,
    actor: UserIdentity,
    studio_service: MessageStudioService,
    state: FSMContext,
) -> None:
    await state.clear()
    await _render_entry(message, actor, studio_service)


@router.callback_query(F.data == "menu:studio")
async def studio_menu_callback(
    callback: CallbackQuery,
    actor: UserIdentity,
    studio_service: MessageStudioService,
    state: FSMContext,
) -> None:
    await callback.answer()
    await state.clear()
    await _render_entry(callback, actor, studio_service)


@router.callback_query(F.data.startswith("studio:new:"))
async def create_draft_callback(
    callback: CallbackQuery,
    actor: UserIdentity,
    studio_service: MessageStudioService,
    state: FSMContext,
) -> None:
    raw_kind = (callback.data or "").split(":")[-1]
    try:
        kind = TemplateKind(raw_kind)
        draft = await studio_service.create_draft(actor, template_kind=kind)
    except (ValueError, ValidationError) as exc:
        await callback.answer(str(exc), show_alert=True)
        return
    await callback.answer()
    await _show_editor(callback, draft, state)


@router.callback_query(F.data.startswith("studio:open:"))
async def open_draft_callback(
    callback: CallbackQuery,
    actor: UserIdentity,
    studio_service: MessageStudioService,
    state: FSMContext,
) -> None:
    draft_id = _parse_positive_int((callback.data or "").split(":")[-1])
    if draft_id is None:
        await callback.answer("شناسه پیش‌نویس نامعتبر است.", show_alert=True)
        return
    draft = await studio_service.get_draft(actor, draft_id)
    if draft is None:
        await callback.answer("پیش‌نویس پیدا نشد یا دسترسی به آن مجاز نیست.", show_alert=True)
        return
    await callback.answer()
    await _show_editor(callback, draft, state)


@router.callback_query(F.data.startswith("studio:rename:"))
async def prompt_rename_callback(
    callback: CallbackQuery,
    actor: UserIdentity,
    studio_service: MessageStudioService,
    state: FSMContext,
) -> None:
    draft_id = _parse_positive_int((callback.data or "").split(":")[-1])
    if draft_id is None or await studio_service.get_draft(actor, draft_id) is None:
        await callback.answer("پیش‌نویس پیدا نشد یا دسترسی به آن مجاز نیست.", show_alert=True)
        return
    await callback.answer()
    await state.set_state(MessageStudioStates.waiting_title)
    await state.update_data(draft_id=draft_id)
    if callback.message is not None:
        await callback.message.edit_text(
            "🏷 عنوان جدید پیش‌نویس را بفرست (حداکثر ۱۲۰ کاراکتر):",
            reply_markup=cancel_step_keyboard(draft_id),
        )


@router.message(StateFilter(MessageStudioStates.waiting_title), F.text)
async def receive_title_handler(
    message: Message,
    actor: UserIdentity,
    studio_service: MessageStudioService,
    state: FSMContext,
) -> None:
    draft_id = (await state.get_data()).get("draft_id")
    if type(draft_id) is not int or draft_id <= 0:
        await state.clear()
        await message.answer("وضعیت ویرایش منقضی شده است؛ از /studio دوباره شروع کن.")
        return
    try:
        draft = await studio_service.rename_draft(actor, draft_id, message.text or "")
    except ValidationError as exc:
        await message.answer(
            f"❌ {escape(str(exc))}",
            reply_markup=cancel_step_keyboard(draft_id),
            parse_mode="HTML",
        )
        return
    await _show_editor(message, draft, state)


@router.callback_query(F.data.startswith("studio:archive:"))
async def archive_draft_callback(
    callback: CallbackQuery,
    actor: UserIdentity,
    studio_service: MessageStudioService,
    state: FSMContext,
) -> None:
    draft_id = _parse_positive_int((callback.data or "").split(":")[-1])
    if draft_id is None or not await studio_service.archive_draft(actor, draft_id):
        await callback.answer("پیش‌نویس پیدا نشد یا دسترسی به آن مجاز نیست.", show_alert=True)
        return
    await state.clear()
    await callback.answer("پیش‌نویس بایگانی شد.")
    await _render_entry(callback, actor, studio_service)


@router.callback_query(F.data.startswith("studio:ai:text:"))
async def prompt_ai_text_callback(
    callback: CallbackQuery,
    actor: UserIdentity,
    studio_service: MessageStudioService,
    gemini_service: GeminiService,
    state: FSMContext,
) -> None:
    draft_id = _parse_positive_int((callback.data or "").rsplit(":", 1)[-1])
    if draft_id is None or await studio_service.get_draft(actor, draft_id) is None:
        await callback.answer("پیش‌نویس پیدا نشد.", show_alert=True)
        return
    if not gemini_service.is_configured:
        await callback.answer("کلید Gemini روی سرور تنظیم نشده است.", show_alert=True)
        return
    await callback.answer()
    await state.set_state(MessageStudioStates.waiting_ai_text_prompt)
    await state.update_data(draft_id=draft_id)
    if callback.message is not None:
        await callback.message.edit_text(
            "✨ بگو چه متنی می‌خواهی بسازم یا متن فعلی را چطور تغییر بدهم.\n"
            "اگر پیش‌نویس متن داشته باشد، هوش مصنوعی آن را هم در نظر می‌گیرد.",
            reply_markup=cancel_step_keyboard(draft_id),
        )


@router.message(StateFilter(MessageStudioStates.waiting_ai_text_prompt), F.text)
async def receive_ai_text_prompt(
    message: Message,
    actor: UserIdentity,
    studio_service: MessageStudioService,
    gemini_service: GeminiService,
    state: FSMContext,
) -> None:
    data = await state.get_data()
    draft_id = data.get("draft_id")
    if type(draft_id) is not int or draft_id <= 0:
        await state.clear()
        await message.answer("این مرحله منقضی شده است؛ از /studio دوباره شروع کن.")
        return
    draft = await studio_service.get_draft(actor, draft_id)
    if draft is None:
        await state.clear()
        await message.answer("پیش‌نویس پیدا نشد.")
        return
    await message.answer("⏳ هوش مصنوعی در حال نوشتن متن است...")
    try:
        generated = await gemini_service.generate_text(
            message.text or "",
            existing_text=draft.text_html,
        )
        updated = await studio_service.set_text(actor, draft_id, escape(generated))
    except (GeminiError, ValidationError) as exc:
        await message.answer(f"❌ {escape(str(exc))}")
        return
    await message.answer("✅ متن ساخته شد و در پیش‌نویس ذخیره شد.")
    await _show_editor(message, updated, state)


@router.callback_query(F.data.startswith("studio:ai:image:"))
async def prompt_ai_image_callback(
    callback: CallbackQuery,
    actor: UserIdentity,
    studio_service: MessageStudioService,
    gemini_service: GeminiService,
    state: FSMContext,
) -> None:
    draft_id = _parse_positive_int((callback.data or "").rsplit(":", 1)[-1])
    if draft_id is None or await studio_service.get_draft(actor, draft_id) is None:
        await callback.answer("پیش‌نویس پیدا نشد.", show_alert=True)
        return
    if not gemini_service.is_configured:
        await callback.answer("کلید Gemini روی سرور تنظیم نشده است.", show_alert=True)
        return
    await callback.answer()
    await state.set_state(MessageStudioStates.waiting_ai_image_prompt)
    await state.update_data(draft_id=draft_id)
    if callback.message is not None:
        await callback.message.edit_text(
            "🎨 عکس موردنظرت را با جزئیات توصیف کن. تصویر ساخته‌شده به همین پیش‌نویس اضافه می‌شود.",
            reply_markup=cancel_step_keyboard(draft_id),
        )


@router.message(StateFilter(MessageStudioStates.waiting_ai_image_prompt), F.text)
async def receive_ai_image_prompt(
    message: Message,
    actor: UserIdentity,
    studio_service: MessageStudioService,
    gemini_service: GeminiService,
    state: FSMContext,
) -> None:
    data = await state.get_data()
    draft_id = data.get("draft_id")
    if type(draft_id) is not int or draft_id <= 0:
        await state.clear()
        await message.answer("این مرحله منقضی شده است؛ از /studio دوباره شروع کن.")
        return
    if await studio_service.get_draft(actor, draft_id) is None:
        await state.clear()
        await message.answer("پیش‌نویس پیدا نشد.")
        return
    await message.answer("⏳ در حال ساخت تصویر با Gemini؛ ممکن است کمی طول بکشد...")
    try:
        generated = await gemini_service.generate_image(message.text or "")
        uploaded = await message.bot.send_photo(
            chat_id=message.chat.id,
            photo=BufferedInputFile(generated.data, filename="glassi-ai-image.png"),
            caption="تصویر ساخته‌شده؛ در حال ذخیره در پیش‌نویس...",
        )
        photo = uploaded.photo[-1]
        updated = await studio_service.add_media_item(
            actor,
            draft_id,
            MediaItemSpec("photo", photo.file_id, photo.file_unique_id),
        )
    except (GeminiError, ValidationError, TelegramAPIError) as exc:
        await message.answer(f"❌ {escape(str(exc))[:500]}")
        return
    await message.answer("✅ تصویر به پیش‌نویس اضافه شد.")
    await _show_editor(message, updated, state)


@router.callback_query(F.data.startswith("studio:content:"))
async def open_content_menu_callback(
    callback: CallbackQuery,
    actor: UserIdentity,
    studio_service: MessageStudioService,
) -> None:
    draft_id = _parse_positive_int((callback.data or "").split(":")[-1])
    draft = await studio_service.get_draft(actor, draft_id) if draft_id else None
    if draft is None:
        await callback.answer("پیام پیدا نشد.", show_alert=True)
        return
    await callback.answer()
    if callback.message is not None:
        await callback.message.edit_text(
            f"<b>✍️ محتوای پیام #{draft.id}</b>\nاینجا متن، عکس و دکمه لینک‌دار را مدیریت کن:",
            reply_markup=draft_content_keyboard(draft.id),
            parse_mode="HTML",
        )


@router.callback_query(F.data.startswith("studio:options:"))
async def open_options_menu_callback(
    callback: CallbackQuery,
    actor: UserIdentity,
    studio_service: MessageStudioService,
) -> None:
    draft_id = _parse_positive_int((callback.data or "").split(":")[-1])
    draft = await studio_service.get_draft(actor, draft_id) if draft_id else None
    if draft is None:
        await callback.answer("پیام پیدا نشد.", show_alert=True)
        return
    await callback.answer()
    if callback.message is not None:
        await callback.message.edit_text(
            (
                f"<b>⚙️ تنظیمات پیام #{draft.id}</b>\n"
                "قالب، عنوان و تنظیمات انتشار را از اینجا تغییر بده:"
            ),
            reply_markup=draft_options_keyboard(draft),
            parse_mode="HTML",
        )


@router.callback_query(F.data.startswith("studio:edit_text:"))
async def prompt_text_callback(
    callback: CallbackQuery,
    actor: UserIdentity,
    studio_service: MessageStudioService,
    state: FSMContext,
) -> None:
    draft_id = _parse_positive_int((callback.data or "").split(":")[-1])
    if draft_id is None or await studio_service.get_draft(actor, draft_id) is None:
        await callback.answer("پیش‌نویس پیدا نشد یا دسترسی به آن مجاز نیست.", show_alert=True)
        return
    await callback.answer()
    await state.set_state(MessageStudioStates.waiting_text)
    await state.update_data(draft_id=draft_id)
    if callback.message is not None:
        await callback.message.edit_text(
            "✍️ متن پیام را بفرست (تگ‌های مجاز HTML تلگرام: "
            "<code>&lt;b&gt;</code>, <code>&lt;i&gt;</code>, <code>&lt;u&gt;</code>, "
            "<code>&lt;s&gt;</code>, <code>&lt;code&gt;</code>, <code>&lt;pre&gt;</code>, "
            '<code>&lt;a href="..."&gt;</code>, <code>&lt;blockquote&gt;</code>, '
            "<code>&lt;tg-spoiler&gt;</code>).",
            reply_markup=cancel_step_keyboard(draft_id),
            parse_mode="HTML",
        )


@router.message(StateFilter(MessageStudioStates.waiting_text), F.text)
async def receive_text_handler(
    message: Message,
    actor: UserIdentity,
    studio_service: MessageStudioService,
    state: FSMContext,
) -> None:
    draft_id = (await state.get_data()).get("draft_id")
    if type(draft_id) is not int or draft_id <= 0:
        await state.clear()
        await message.answer("وضعیت ویرایش منقضی شده است؛ از /studio دوباره شروع کن.")
        return
    try:
        draft = await studio_service.set_text(actor, draft_id, message.text or "")
    except ValidationError as exc:
        await message.answer(
            f"❌ {escape(str(exc))}\nلطفاً متن اصلاح‌شده را بفرست.",
            reply_markup=cancel_step_keyboard(draft_id),
            parse_mode="HTML",
        )
        return
    await _show_editor(message, draft, state)


@router.callback_query(F.data.startswith("studio:buttons:"))
async def manage_buttons_callback(
    callback: CallbackQuery,
    actor: UserIdentity,
    studio_service: MessageStudioService,
) -> None:
    draft_id = _parse_positive_int((callback.data or "").split(":")[-1])
    draft = await studio_service.get_draft(actor, draft_id) if draft_id else None
    if draft is None:
        await callback.answer("پیش‌نویس پیدا نشد یا دسترسی به آن مجاز نیست.", show_alert=True)
        return
    await callback.answer()
    if callback.message is not None:
        await callback.message.edit_text(
            f"<b>🔘 مدیریت دکمه‌های پیش‌نویس #{draft.id}</b>\nتعداد ردیف‌ها: {len(draft.buttons)}",
            reply_markup=buttons_manager_keyboard(draft),
            parse_mode="HTML",
        )


def _extract_quick_links(message: Message) -> list[str]:
    raw = message.text or message.caption or ""
    candidates = re.findall(r"https?://[^\s<>]+", raw)
    for entity in [*(message.entities or []), *(message.caption_entities or [])]:
        if entity.type == "text_link" and entity.url:
            candidates.append(entity.url)
    links: list[str] = []
    for candidate in candidates:
        candidate = candidate.rstrip(".,;!?)،؛")
        parsed = urlsplit(candidate)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            continue
        if candidate not in links:
            links.append(candidate)
    return links


def _quick_button_label(url: str, index: int) -> str:
    host = (urlsplit(url).hostname or "").removeprefix("www.")
    return host[:64] if host else f"لینک {index + 1}"


@router.callback_query(F.data.startswith("studio:quick:start:"))
async def quick_buttons_start(
    callback: CallbackQuery,
    actor: UserIdentity,
    studio_service: MessageStudioService,
    state: FSMContext,
) -> None:
    parts = (callback.data or "").split(":")
    if len(parts) != 5 or parts[3] not in {"plain", "colored"}:
        await callback.answer("درخواست نامعتبر است.", show_alert=True)
        return
    mode, draft_id = parts[3], _parse_positive_int(parts[4])
    if draft_id is None or await studio_service.get_draft(actor, draft_id) is None:
        await callback.answer("پیش‌نویس پیدا نشد.", show_alert=True)
        return
    await callback.answer()
    await state.set_state(MessageStudioStates.waiting_quick_links)
    await state.update_data(
        draft_id=draft_id, quick_mode=mode, quick_links=[], quick_color="none", quick_per_row=1
    )
    if callback.message is not None:
        await callback.message.edit_text(
            "🔗 لینک را بفرست یا پیامی را که لینک داخلش است فوروارد کن.\n"
            "می‌توانی چند لینک را هم‌زمان بفرستی؛ هر لینک یک دکمه می‌شود.\n\n"
            "نکته: دکمه‌های شیشه‌ای تلگرام همیشه زیر پیام نمایش داده می‌شوند؛ "
            "جای آن‌ها بالای پیام قابل تنظیم نیست.",
            reply_markup=cancel_step_keyboard(draft_id),
        )


@router.message(StateFilter(MessageStudioStates.waiting_quick_links))
async def receive_quick_links(
    message: Message,
    state: FSMContext,
) -> None:
    data = await state.get_data()
    draft_id = data.get("draft_id")
    if type(draft_id) is not int or draft_id <= 0:
        await state.clear()
        await message.answer("این مرحله منقضی شده است؛ دوباره از استودیو شروع کن.")
        return
    links = _extract_quick_links(message)
    if not links:
        await message.answer(
            "لینکی پیدا نکردم. یک لینک کامل مثل https://example.com بفرست "
            "یا پیام حاوی لینک را فوروارد کن.",
            reply_markup=cancel_step_keyboard(draft_id),
        )
        return
    if len(links) > 20:
        await message.answer("در هر نوبت حداکثر ۲۰ لینک بفرست.")
        return
    await state.update_data(quick_links=links, quick_labels=[])
    await state.set_state(MessageStudioStates.waiting_quick_labels)
    await message.answer(
        f"✅ {len(links)} لینک پیدا شد. حالا اسم دکمه‌ها را به همان ترتیب بفرست؛ "
        "هر اسم در یک خط.\n\n"
        "مثلاً اگر دو لینک فرستادی:\n"
        "ورود به سایت\n"
        "عضویت در کانال\n\n"
        "اسم‌ها دقیقاً به همان ترتیب به لینک‌ها وصل می‌شوند.",
        reply_markup=cancel_step_keyboard(draft_id),
    )


@router.message(StateFilter(MessageStudioStates.waiting_quick_labels), F.text)
async def receive_quick_labels(message: Message, state: FSMContext) -> None:
    data = await state.get_data()
    draft_id = data.get("draft_id")
    links = data.get("quick_links")
    if (
        type(draft_id) is not int
        or draft_id <= 0
        or not isinstance(links, list)
        or not links
    ):
        await state.clear()
        await message.answer("این مرحله منقضی شده است؛ دوباره از استودیو شروع کن.")
        return
    labels = [line.strip() for line in (message.text or "").splitlines() if line.strip()]
    if len(labels) != len(links):
        await message.answer(
            f"برای {len(links)} لینک، دقیقاً {len(links)} اسم جداگانه بفرست؛ هر اسم در یک خط.",
            reply_markup=cancel_step_keyboard(draft_id),
        )
        return
    if any(len(label) > 64 for label in labels):
        await message.answer(
            "اسم هر دکمه باید حداکثر ۶۴ کاراکتر باشد. دوباره اسم‌ها را بفرست.",
            reply_markup=cancel_step_keyboard(draft_id),
        )
        return
    await state.update_data(quick_labels=labels)
    if data.get("quick_mode") == "colored":
        await message.answer(
            "🎨 رنگ دکمه‌ها را انتخاب کن:",
            reply_markup=quick_color_keyboard(draft_id),
        )
    else:
        await message.answer(
            f"✅ اسم {len(labels)} دکمه ثبت شد. چند دکمه در هر ردیف باشد؟",
            reply_markup=quick_layout_keyboard(draft_id),
        )


@router.callback_query(F.data.startswith("studio:quick:color:"))
async def quick_buttons_color(
    callback: CallbackQuery,
    state: FSMContext,
) -> None:
    parts = (callback.data or "").split(":")
    if len(parts) != 5 or parts[3] not in {"primary", "success", "danger"}:
        await callback.answer("رنگ انتخابی معتبر نیست.", show_alert=True)
        return
    draft_id = _parse_positive_int(parts[4])
    data = await state.get_data()
    if draft_id is None or data.get("draft_id") != draft_id or not data.get("quick_links"):
        await callback.answer("مرحله ساخت دکمه منقضی شده است.", show_alert=True)
        return
    await state.update_data(quick_color=parts[3])
    await callback.answer()
    if callback.message is not None:
        await callback.message.edit_text(
            "چیدمان دکمه‌ها را انتخاب کن. هر ردیف می‌تواند ۱ تا ۴ دکمه داشته باشد:",
            reply_markup=quick_layout_keyboard(draft_id),
        )


@router.callback_query(F.data.startswith("studio:quick:layout:"))
async def quick_buttons_layout(
    callback: CallbackQuery,
    state: FSMContext,
) -> None:
    parts = (callback.data or "").split(":")
    if len(parts) != 5 or parts[3] not in {"1", "2", "3", "4"}:
        await callback.answer("چیدمان نامعتبر است.", show_alert=True)
        return
    per_row = int(parts[3])
    draft_id = _parse_positive_int(parts[4])
    data = await state.get_data()
    links = data.get("quick_links")
    if (
        draft_id is None
        or data.get("draft_id") != draft_id
        or not isinstance(links, list)
        or not links
    ):
        await callback.answer("مرحله ساخت دکمه منقضی شده است.", show_alert=True)
        return
    await state.update_data(quick_per_row=per_row)
    color = data.get("quick_color", "none")
    labels = data.get("quick_labels")
    if not isinstance(labels, list) or len(labels) != len(links):
        await callback.answer(
            "اسم دکمه‌ها ثبت نشده است؛ ساخت دکمه را دوباره شروع کن.",
            show_alert=True,
        )
        return
    rows = [labels[i : i + per_row] for i in range(0, len(labels), per_row)]
    preview = "\n".join("  |  ".join(row) for row in rows)
    color_label = {"primary": "آبی", "success": "سبز", "danger": "قرمز", "none": "بدون رنگ"}[color]
    await callback.answer()
    if callback.message is not None:
        await callback.message.edit_text(
            f"👁 <b>پیش‌نمایش دکمه‌ها</b>\n"
            f"تعداد: {len(links)}\nرنگ: {color_label}\n"
            f"چیدمان: {per_row} دکمه در هر ردیف\n\n"
            f"<code>{escape(preview)}</code>\n\n"
            "عنوان‌ها همان اسم‌هایی هستند که وارد کردی. "
            "با تأیید، دکمه‌های فعلی این پیش‌نویس جایگزین می‌شوند.",
            reply_markup=quick_confirm_keyboard(
                draft_id,
                mode=data.get("quick_mode", "colored"),
            ),
            parse_mode="HTML",
        )


@router.callback_query(F.data.startswith("studio:quick:confirm:"))
async def quick_buttons_confirm(
    callback: CallbackQuery,
    actor: UserIdentity,
    studio_service: MessageStudioService,
    state: FSMContext,
) -> None:
    draft_id = _parse_positive_int((callback.data or "").rsplit(":", 1)[-1])
    data = await state.get_data()
    links = data.get("quick_links")
    if (
        draft_id is None
        or data.get("draft_id") != draft_id
        or not isinstance(links, list)
        or not links
    ):
        await callback.answer("مرحله ساخت دکمه منقضی شده است.", show_alert=True)
        return
    draft = await studio_service.get_draft(actor, draft_id)
    if draft is None:
        await callback.answer("پیش‌نویس پیدا نشد.", show_alert=True)
        return
    per_row = data.get("quick_per_row", 1)
    color = data.get("quick_color", "none")
    labels = data.get("quick_labels")
    if not isinstance(labels, list) or len(labels) != len(links):
        await callback.answer(
            "اسم دکمه‌ها ثبت نشده است؛ دوباره شروع کن.",
            show_alert=True,
        )
        return
    if type(per_row) is not int or per_row not in {1, 2, 3, 4}:
        await callback.answer("چیدمان ذخیره‌شده نامعتبر است.", show_alert=True)
        return
    lines = []
    color_alias = {"primary": "blue", "success": "green", "danger": "red"}
    for label, url in zip(labels, links, strict=True):
        if color == "none":
            lines.append(f"{label} | url | {url}")
        else:
            parsed_color = color_alias.get(color)
            if parsed_color is None:
                await callback.answer("رنگ ذخیره‌شده نامعتبر است.", show_alert=True)
                return
            lines.append(f"{label} | url | {url} | {parsed_color}")
    raw_rows = []
    for index in range(0, len(lines), per_row):
        raw_rows.append(" ;; ".join(lines[index : index + per_row]))
    try:
        updated = await studio_service.set_buttons_from_text(actor, draft_id, "\n".join(raw_rows))
    except ValidationError as exc:
        await callback.answer(str(exc), show_alert=True)
        return
    await callback.answer("دکمه‌ها ذخیره شدند.")
    await state.update_data(quick_links=[], quick_labels=[], quick_mode=None)
    await _show_editor(callback, updated, state)


@router.callback_query(F.data.startswith("studio:buttons_input:"))
async def prompt_buttons_callback(
    callback: CallbackQuery,
    actor: UserIdentity,
    studio_service: MessageStudioService,
    state: FSMContext,
) -> None:
    draft_id = _parse_positive_int((callback.data or "").split(":")[-1])
    if draft_id is None or await studio_service.get_draft(actor, draft_id) is None:
        await callback.answer("پیش‌نویس پیدا نشد یا دسترسی به آن مجاز نیست.", show_alert=True)
        return
    await callback.answer()
    await state.set_state(MessageStudioStates.waiting_buttons)
    await state.update_data(draft_id=draft_id)
    if callback.message is not None:
        await callback.message.edit_text(
            "🔘 دکمه‌ها را خط‌به‌خط بفرست (برای دو دکمه در یک ردیف "
            "از <code>;;</code> استفاده کن؛ دکمه‌های عمومی مجاز: لینک، ربات، کانال، WebApp):\n\n"
            "<code>وب‌سایت | https://example.com ;; کانال | @mychannel\n"
            "شروع ربات | bot | mybot?start=promo | آبی\n"
            "مینی‌اپ | webapp | https://app.example.com | سبز</code>",
            reply_markup=cancel_step_keyboard(draft_id),
            parse_mode="HTML",
        )


@router.message(StateFilter(MessageStudioStates.waiting_buttons), F.text)
async def receive_buttons_handler(
    message: Message,
    actor: UserIdentity,
    studio_service: MessageStudioService,
    state: FSMContext,
) -> None:
    draft_id = (await state.get_data()).get("draft_id")
    if type(draft_id) is not int or draft_id <= 0:
        await state.clear()
        await message.answer("وضعیت ویرایش منقضی شده است؛ از /studio دوباره شروع کن.")
        return
    try:
        draft = await studio_service.set_buttons_from_text(actor, draft_id, message.text or "")
    except ValidationError as exc:
        await message.answer(
            f"❌ {escape(str(exc))}",
            reply_markup=cancel_step_keyboard(draft_id),
            parse_mode="HTML",
        )
        return
    await _show_editor(message, draft, state)


@router.callback_query(F.data.startswith("studio:btn_del:"))
async def delete_button_row_callback(
    callback: CallbackQuery,
    actor: UserIdentity,
    studio_service: MessageStudioService,
) -> None:
    parts = (callback.data or "").split(":")
    draft_id = _parse_positive_int(parts[2]) if len(parts) == 4 else None
    if draft_id is None or not parts[3].isdecimal():
        await callback.answer("درخواست نامعتبر است.", show_alert=True)
        return
    try:
        draft = await studio_service.delete_button_row(actor, draft_id, int(parts[3]))
    except ValidationError as exc:
        await callback.answer(str(exc), show_alert=True)
        return
    await callback.answer("ردیف حذف شد.")
    if callback.message is not None:
        await callback.message.edit_text(
            f"<b>🔘 مدیریت دکمه‌های پیش‌نویس #{draft.id}</b>",
            reply_markup=buttons_manager_keyboard(draft),
            parse_mode="HTML",
        )


@router.callback_query(F.data.startswith("studio:btn_mv:"))
async def move_button_row_callback(
    callback: CallbackQuery,
    actor: UserIdentity,
    studio_service: MessageStudioService,
) -> None:
    parts = (callback.data or "").split(":")
    draft_id = _parse_positive_int(parts[2]) if len(parts) == 5 else None
    if draft_id is None or not parts[3].isdecimal() or parts[4] not in {"1", "-1"}:
        await callback.answer("درخواست نامعتبر است.", show_alert=True)
        return
    try:
        draft = await studio_service.move_button_row(actor, draft_id, int(parts[3]), int(parts[4]))
    except ValidationError as exc:
        await callback.answer(str(exc), show_alert=True)
        return
    await callback.answer()
    if callback.message is not None:
        await callback.message.edit_text(
            f"<b>🔘 مدیریت دکمه‌های پیش‌نویس #{draft.id}</b>",
            reply_markup=buttons_manager_keyboard(draft),
            parse_mode="HTML",
        )


@router.callback_query(F.data.startswith("studio:btn_clear:"))
async def clear_buttons_callback(
    callback: CallbackQuery,
    actor: UserIdentity,
    studio_service: MessageStudioService,
) -> None:
    draft_id = _parse_positive_int((callback.data or "").split(":")[-1])
    if draft_id is None:
        await callback.answer("درخواست نامعتبر است.", show_alert=True)
        return
    try:
        draft = await studio_service.clear_buttons(actor, draft_id)
    except ValidationError as exc:
        await callback.answer(str(exc), show_alert=True)
        return
    await callback.answer("همه دکمه‌ها پاک شدند.")
    if callback.message is not None:
        await callback.message.edit_text(
            f"<b>🔘 مدیریت دکمه‌های پیش‌نویس #{draft.id}</b>",
            reply_markup=buttons_manager_keyboard(draft),
            parse_mode="HTML",
        )


@router.callback_query(F.data.startswith("studio:media:"))
async def manage_media_callback(
    callback: CallbackQuery,
    actor: UserIdentity,
    studio_service: MessageStudioService,
) -> None:
    draft_id = _parse_positive_int((callback.data or "").split(":")[-1])
    draft = await studio_service.get_draft(actor, draft_id) if draft_id else None
    if draft is None:
        await callback.answer("پیش‌نویس پیدا نشد یا دسترسی به آن مجاز نیست.", show_alert=True)
        return
    await callback.answer()
    if callback.message is not None:
        await callback.message.edit_text(
            f"<b>🖼 مدیریت رسانه پیش‌نویس #{draft.id}</b>\nتعداد آیتم‌های فعلی: {len(draft.media)}",
            reply_markup=media_manager_keyboard(draft),
            parse_mode="HTML",
        )


@router.callback_query(F.data.startswith("studio:media_input:"))
async def prompt_media_callback(
    callback: CallbackQuery,
    actor: UserIdentity,
    studio_service: MessageStudioService,
    state: FSMContext,
) -> None:
    draft_id = _parse_positive_int((callback.data or "").split(":")[-1])
    if draft_id is None or await studio_service.get_draft(actor, draft_id) is None:
        await callback.answer("پیش‌نویس پیدا نشد یا دسترسی به آن مجاز نیست.", show_alert=True)
        return
    await callback.answer()
    await state.set_state(MessageStudioStates.waiting_media)
    await state.update_data(draft_id=draft_id)
    if callback.message is not None:
        await callback.message.edit_text(
            "🖼 عکس، ویدئو یا فایل را ارسال کن (فقط <code>file_id</code> ذخیره می‌شود).\n"
            "برای ساخت آلبوم خروجی، رسانه‌ها را دانه به دانه بفرست و در پایان "
            "«بازگشت به ویرایشگر» را بزن (گروه‌بندی خودکار media_group_id در این فاز فعال نیست).",
            reply_markup=cancel_step_keyboard(draft_id),
            parse_mode="HTML",
        )


@router.message(StateFilter(MessageStudioStates.waiting_media), F.photo | F.video | F.document)
async def receive_media_handler(
    message: Message,
    actor: UserIdentity,
    studio_service: MessageStudioService,
    state: FSMContext,
) -> None:
    draft_id = (await state.get_data()).get("draft_id")
    if type(draft_id) is not int or draft_id <= 0:
        await state.clear()
        await message.answer("وضعیت ویرایش منقضی شده است؛ از /studio دوباره شروع کن.")
        return

    if message.photo:
        photo = message.photo[-1]
        item = MediaItemSpec("photo", photo.file_id, photo.file_unique_id)
    elif message.video:
        item = MediaItemSpec("video", message.video.file_id, message.video.file_unique_id)
    elif message.document:
        item = MediaItemSpec("document", message.document.file_id, message.document.file_unique_id)
    else:
        return

    try:
        draft = await studio_service.add_media_item(actor, draft_id, item)
    except ValidationError as exc:
        await message.answer(
            f"❌ {escape(str(exc))}",
            reply_markup=cancel_step_keyboard(draft_id),
            parse_mode="HTML",
        )
        return
    await message.answer(
        f"✅ رسانه ثبت شد (تعداد کل: {len(draft.media)} · نوع: "
        f"<code>{draft.content_type.value}</code>).\n"
        "می‌توانی رسانه بعدی را بفرستی یا دکمه بازگشت به ویرایشگر را بزنی.",
        reply_markup=cancel_step_keyboard(draft_id),
        parse_mode="HTML",
    )


@router.message(StateFilter(MessageStudioStates.waiting_media))
async def invalid_media_input_fallback(message: Message, state: FSMContext) -> None:
    draft_id = (await state.get_data()).get("draft_id")
    markup = cancel_step_keyboard(draft_id) if type(draft_id) is int else None
    await message.answer(
        "لطفاً عکس، ویدئو یا فایل بفرست یا دکمه بازگشت را بزن.",
        reply_markup=markup,
    )


@router.callback_query(F.data.startswith("studio:media_clear:"))
async def clear_media_callback(
    callback: CallbackQuery,
    actor: UserIdentity,
    studio_service: MessageStudioService,
) -> None:
    draft_id = _parse_positive_int((callback.data or "").split(":")[-1])
    if draft_id is None:
        await callback.answer("درخواست نامعتبر است.", show_alert=True)
        return
    try:
        draft = await studio_service.clear_media(actor, draft_id)
    except ValidationError as exc:
        await callback.answer(str(exc), show_alert=True)
        return
    await callback.answer("رسانه‌ها پاک شدند.")
    if callback.message is not None:
        await callback.message.edit_text(
            f"<b>🖼 مدیریت رسانه پیش‌نویس #{draft.id}</b>\nتعداد آیتم‌های فعلی: 0",
            reply_markup=media_manager_keyboard(draft),
            parse_mode="HTML",
        )


@router.callback_query(F.data.startswith("studio:opt:silent:"))
async def toggle_silent_callback(
    callback: CallbackQuery,
    actor: UserIdentity,
    studio_service: MessageStudioService,
    state: FSMContext,
) -> None:
    draft_id = _parse_positive_int((callback.data or "").split(":")[-1])
    if draft_id is None:
        await callback.answer("درخواست نامعتبر است.", show_alert=True)
        return
    try:
        draft = await studio_service.toggle_silent(actor, draft_id)
    except ValidationError as exc:
        await callback.answer(str(exc), show_alert=True)
        return
    await callback.answer("تنظیم ذخیره شد.")
    await _show_editor(callback, draft, state)


@router.callback_query(F.data.startswith("studio:preview:"))
async def preview_callback(
    callback: CallbackQuery,
    actor: UserIdentity,
    studio_service: MessageStudioService,
    publishing_service: PublishingService,
    state: FSMContext,
) -> None:
    draft_id = _parse_positive_int((callback.data or "").split(":")[-1])
    if draft_id is None or callback.message is None or callback.bot is None:
        await callback.answer("درخواست نامعتبر است.", show_alert=True)
        return
    try:
        await publishing_service.preview_in_private_chat(
            callback.bot,
            actor=actor,
            private_chat_id=callback.message.chat.id,
            draft_id=draft_id,
        )
        draft = await studio_service.get_draft(actor, draft_id)
    except ValidationError as exc:
        await callback.answer(str(exc), show_alert=True)
        return
    if draft is None:
        await callback.answer("پیش‌نویس پیدا نشد یا دسترسی به آن مجاز نیست.", show_alert=True)
        return
    await callback.answer("پیش‌نمایش در چت خصوصی ارسال شد.")
    await _show_editor(callback.message, draft, state)


@router.callback_query(F.data.startswith("studio:tpl_save:"))
async def prompt_save_template_callback(
    callback: CallbackQuery,
    actor: UserIdentity,
    studio_service: MessageStudioService,
    state: FSMContext,
) -> None:
    draft_id = _parse_positive_int((callback.data or "").split(":")[-1])
    if draft_id is None or await studio_service.get_draft(actor, draft_id) is None:
        await callback.answer("پیش‌نویس پیدا نشد یا دسترسی به آن مجاز نیست.", show_alert=True)
        return
    await callback.answer()
    await state.set_state(MessageStudioStates.waiting_template_save_title)
    await state.update_data(draft_id=draft_id)
    if callback.message is not None:
        await callback.message.edit_text(
            "💾 عنوان قالب شخصی جدید را بفرست (حداکثر ۱۲۰ کاراکتر):",
            reply_markup=cancel_step_keyboard(draft_id),
        )


@router.message(StateFilter(MessageStudioStates.waiting_template_save_title), F.text)
async def receive_save_template_title_handler(
    message: Message,
    actor: UserIdentity,
    studio_service: MessageStudioService,
    state: FSMContext,
) -> None:
    draft_id = (await state.get_data()).get("draft_id")
    if type(draft_id) is not int or draft_id <= 0:
        await state.clear()
        await message.answer("وضعیت عملیات منقضی شده است؛ از /studio دوباره شروع کن.")
        return
    try:
        tpl = await studio_service.create_template_from_draft(
            actor,
            draft_id,
            title=message.text or "",
        )
        draft = await studio_service.get_draft(actor, draft_id)
    except ValidationError as exc:
        await message.answer(
            f"❌ {escape(str(exc))}",
            reply_markup=cancel_step_keyboard(draft_id),
            parse_mode="HTML",
        )
        return
    await message.answer(f"✅ قالب شخصی «{escape(tpl.title)}» ذخیره شد.", parse_mode="HTML")
    if draft is not None:
        await _show_editor(message, draft, state)


@router.callback_query(F.data.startswith("studio:tpl_list:"))
async def list_templates_callback(
    callback: CallbackQuery,
    actor: UserIdentity,
    studio_service: MessageStudioService,
) -> None:
    raw_draft = (callback.data or "").split(":")[-1]
    if not raw_draft.isdecimal():
        await callback.answer("درخواست نامعتبر است.", show_alert=True)
        return
    apply_draft_id = int(raw_draft)
    if apply_draft_id > 0 and await studio_service.get_draft(actor, apply_draft_id) is None:
        await callback.answer("پیش‌نویس پیدا نشد یا دسترسی به آن مجاز نیست.", show_alert=True)
        return
    templates = await studio_service.list_templates(actor)
    await callback.answer()
    if callback.message is not None:
        header = (
            "<b>📂 انتخاب قالب برای اعمال روی پیش‌نویس</b>"
            if apply_draft_id > 0
            else "<b>📂 قالب‌های شخصی من</b>"
        )
        body = "هنوز قالب شخصی ذخیره نکرده‌ای." if not templates else "یک قالب را انتخاب کن:"
        await callback.message.edit_text(
            f"{header}\n{body}",
            reply_markup=templates_list_keyboard(templates, apply_draft_id=apply_draft_id),
            parse_mode="HTML",
        )


@router.callback_query(F.data.startswith("studio:tpl_open:"))
async def open_template_callback(
    callback: CallbackQuery,
    actor: UserIdentity,
    studio_service: MessageStudioService,
    state: FSMContext,
) -> None:
    tpl_id = _parse_positive_int((callback.data or "").split(":")[-1])
    tpl = await studio_service.get_template(actor, tpl_id) if tpl_id else None
    if tpl is None:
        await callback.answer("قالب پیدا نشد یا دسترسی به آن مجاز نیست.", show_alert=True)
        return
    await callback.answer()
    await state.clear()
    if callback.message is not None:
        await callback.message.edit_text(
            _template_summary(tpl),
            reply_markup=template_detail_keyboard(tpl.id),
            parse_mode="HTML",
        )


@router.callback_query(F.data.startswith("studio:tpl_apply:"))
async def apply_template_callback(
    callback: CallbackQuery,
    actor: UserIdentity,
    studio_service: MessageStudioService,
    state: FSMContext,
) -> None:
    parts = (callback.data or "").split(":")
    draft_id = _parse_positive_int(parts[2]) if len(parts) == 4 else None
    tpl_id = _parse_positive_int(parts[3]) if len(parts) == 4 else None
    if draft_id is None or tpl_id is None:
        await callback.answer("درخواست نامعتبر است.", show_alert=True)
        return
    try:
        draft = await studio_service.apply_template_to_draft(actor, draft_id, tpl_id)
    except ValidationError as exc:
        await callback.answer(str(exc), show_alert=True)
        return
    await callback.answer("قالب روی پیش‌نویس اعمال شد.")
    await _show_editor(callback, draft, state)


@router.callback_query(F.data.startswith("studio:tpl_rename:"))
async def prompt_template_rename_callback(
    callback: CallbackQuery,
    actor: UserIdentity,
    studio_service: MessageStudioService,
    state: FSMContext,
) -> None:
    tpl_id = _parse_positive_int((callback.data or "").split(":")[-1])
    if tpl_id is None or await studio_service.get_template(actor, tpl_id) is None:
        await callback.answer("قالب پیدا نشد یا دسترسی به آن مجاز نیست.", show_alert=True)
        return
    await callback.answer()
    await state.set_state(MessageStudioStates.waiting_template_title)
    await state.update_data(template_id=tpl_id)
    if callback.message is not None:
        await callback.message.edit_text(
            "🏷 عنوان جدید قالب را بفرست:",
            reply_markup=cancel_template_step_keyboard(tpl_id),
        )


@router.message(StateFilter(MessageStudioStates.waiting_template_title), F.text)
async def receive_template_title_handler(
    message: Message,
    actor: UserIdentity,
    studio_service: MessageStudioService,
    state: FSMContext,
) -> None:
    tpl_id = (await state.get_data()).get("template_id")
    if type(tpl_id) is not int or tpl_id <= 0:
        await state.clear()
        return
    try:
        tpl = await studio_service.update_template(actor, tpl_id, title=message.text or "")
    except ValidationError as exc:
        await message.answer(
            f"❌ {escape(str(exc))}",
            reply_markup=cancel_template_step_keyboard(tpl_id),
            parse_mode="HTML",
        )
        return
    await state.clear()
    await message.answer(
        _template_summary(tpl),
        reply_markup=template_detail_keyboard(tpl.id),
        parse_mode="HTML",
    )


@router.callback_query(F.data.startswith("studio:tpl_edit_text:"))
async def prompt_template_text_callback(
    callback: CallbackQuery,
    actor: UserIdentity,
    studio_service: MessageStudioService,
    state: FSMContext,
) -> None:
    tpl_id = _parse_positive_int((callback.data or "").split(":")[-1])
    if tpl_id is None or await studio_service.get_template(actor, tpl_id) is None:
        await callback.answer("قالب پیدا نشد یا دسترسی به آن مجاز نیست.", show_alert=True)
        return
    await callback.answer()
    await state.set_state(MessageStudioStates.waiting_template_text)
    await state.update_data(template_id=tpl_id)
    if callback.message is not None:
        await callback.message.edit_text(
            "✍️ متن HTML جدید قالب را بفرست:",
            reply_markup=cancel_template_step_keyboard(tpl_id),
        )


@router.message(StateFilter(MessageStudioStates.waiting_template_text), F.text)
async def receive_template_text_handler(
    message: Message,
    actor: UserIdentity,
    studio_service: MessageStudioService,
    state: FSMContext,
) -> None:
    tpl_id = (await state.get_data()).get("template_id")
    if type(tpl_id) is not int or tpl_id <= 0:
        await state.clear()
        return
    try:
        tpl = await studio_service.update_template(actor, tpl_id, raw_html=message.text or "")
    except ValidationError as exc:
        await message.answer(
            f"❌ {escape(str(exc))}",
            reply_markup=cancel_template_step_keyboard(tpl_id),
            parse_mode="HTML",
        )
        return
    await state.clear()
    await message.answer(
        _template_summary(tpl),
        reply_markup=template_detail_keyboard(tpl.id),
        parse_mode="HTML",
    )


@router.callback_query(F.data.startswith("studio:tpl_edit_btns:"))
async def prompt_template_buttons_callback(
    callback: CallbackQuery,
    actor: UserIdentity,
    studio_service: MessageStudioService,
    state: FSMContext,
) -> None:
    tpl_id = _parse_positive_int((callback.data or "").split(":")[-1])
    if tpl_id is None or await studio_service.get_template(actor, tpl_id) is None:
        await callback.answer("قالب پیدا نشد یا دسترسی به آن مجاز نیست.", show_alert=True)
        return
    await callback.answer()
    await state.set_state(MessageStudioStates.waiting_template_buttons)
    await state.update_data(template_id=tpl_id)
    if callback.message is not None:
        await callback.message.edit_text(
            "🔘 دکمه‌های جدید قالب را خط‌به‌خط بفرست (لینک، ربات، کانال یا WebApp):",
            reply_markup=cancel_template_step_keyboard(tpl_id),
        )


@router.message(StateFilter(MessageStudioStates.waiting_template_buttons), F.text)
async def receive_template_buttons_handler(
    message: Message,
    actor: UserIdentity,
    studio_service: MessageStudioService,
    state: FSMContext,
) -> None:
    tpl_id = (await state.get_data()).get("template_id")
    if type(tpl_id) is not int or tpl_id <= 0:
        await state.clear()
        return
    try:
        tpl = await studio_service.update_template(
            actor,
            tpl_id,
            raw_buttons_text=message.text or "",
        )
    except ValidationError as exc:
        await message.answer(
            f"❌ {escape(str(exc))}",
            reply_markup=cancel_template_step_keyboard(tpl_id),
            parse_mode="HTML",
        )
        return
    await state.clear()
    await message.answer(
        _template_summary(tpl),
        reply_markup=template_detail_keyboard(tpl.id),
        parse_mode="HTML",
    )


@router.callback_query(F.data.startswith("studio:tpl_del:"))
async def delete_template_callback(
    callback: CallbackQuery,
    actor: UserIdentity,
    studio_service: MessageStudioService,
    state: FSMContext,
) -> None:
    tpl_id = _parse_positive_int((callback.data or "").split(":")[-1])
    if tpl_id is None or not await studio_service.delete_template(actor, tpl_id):
        await callback.answer("قالب پیدا نشد یا دسترسی به آن مجاز نیست.", show_alert=True)
        return
    await state.clear()
    templates = await studio_service.list_templates(actor)
    await callback.answer("قالب حذف شد.")
    if callback.message is not None:
        body = "هنوز قالب شخصی ذخیره نکرده‌ای." if not templates else "یک قالب را انتخاب کن:"
        await callback.message.edit_text(
            f"<b>📂 قالب‌های شخصی من</b>\n{body}",
            reply_markup=templates_list_keyboard(templates, apply_draft_id=0),
            parse_mode="HTML",
        )


@router.message(
    StateFilter(
        MessageStudioStates.waiting_text,
        MessageStudioStates.waiting_buttons,
        MessageStudioStates.waiting_title,
        MessageStudioStates.waiting_template_save_title,
        MessageStudioStates.waiting_template_title,
        MessageStudioStates.waiting_template_text,
        MessageStudioStates.waiting_template_buttons,
    )
)
async def invalid_text_input_fallback(message: Message, state: FSMContext) -> None:
    data = await state.get_data()
    draft_id = data.get("draft_id")
    tpl_id = data.get("template_id")
    if type(draft_id) is int and draft_id > 0:
        markup = cancel_step_keyboard(draft_id)
    elif type(tpl_id) is int and tpl_id > 0:
        markup = cancel_template_step_keyboard(tpl_id)
    else:
        markup = None
    await message.answer(
        "لطفاً ورودی را به‌صورت متن ارسال کن یا دکمه بازگشت را بزن.",
        reply_markup=markup,
    )


@router.callback_query(F.data.startswith("studio:publish_menu:"))
async def publish_menu_callback(
    callback: CallbackQuery,
    actor: UserIdentity,
    studio_service: MessageStudioService,
    destination_service: DestinationService,
    publishing_service: PublishingService,
    state: FSMContext,
) -> None:
    draft_id = _parse_positive_int((callback.data or "").split(":")[-1])
    if draft_id is None:
        await callback.answer("شناسه پیش‌نویس نامعتبر است.", show_alert=True)
        return
    draft = await studio_service.get_draft(actor, draft_id)
    if draft is None:
        await callback.answer("پیش‌نویس پیدا نشد یا دسترسی به آن مجاز نیست.", show_alert=True)
        return
    try:
        publishing_service.validate_draft_for_publish(draft)
    except ValidationError as exc:
        await callback.answer(str(exc), show_alert=True)
        return

    destinations = [d for d in await destination_service.list_destinations() if d.is_active]
    if not destinations:
        await callback.answer("هیچ مقصد فعالی ثبت نشده است.", show_alert=True)
        return

    batch_token = secrets.token_hex(8)
    await state.set_state(MessageStudioStates.selecting_destinations)
    await state.update_data(
        draft_id=draft.id,
        selected_destinations=[],
        publish_batch_token=batch_token,
    )
    await callback.answer()
    if callback.message is not None:
        await callback.message.edit_text(
            "<b>🚀 انتخاب مقصدهای انتشار</b>\nمقصدهای موردنظر را تیک بزن و سپس انتشار را تایید کن:",
            reply_markup=destination_picker_keyboard(draft.id, destinations, set(), batch_token),
            parse_mode="HTML",
        )


_SCHEDULE_DELAY_RE = re.compile(r"(\\d+)\\s*(روز|هفته|ماه|ساعت|دقیقه|ثانیه)")


def _parse_schedule_delay(raw: str) -> int | None:
    normalized = raw.translate(
        str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")
    )
    matches = list(_SCHEDULE_DELAY_RE.finditer(normalized))
    if not matches:
        return None
    remainder = _SCHEDULE_DELAY_RE.sub("", normalized)
    if re.search(r"[^\\s،,;+]", remainder):
        return None
    factors = {
        "ثانیه": 1,
        "دقیقه": 60,
        "ساعت": 3600,
        "روز": 86400,
        "هفته": 604800,
        "ماه": 2592000,
    }
    seconds = sum(int(match.group(1)) * factors[match.group(2)] for match in matches)
    return seconds if 0 < seconds <= 365 * 86400 else None


@router.callback_query(F.data.startswith("studio:schedule:"))
async def schedule_prompt_callback(
    callback: CallbackQuery,
    actor: UserIdentity,
    studio_service: MessageStudioService,
    destination_service: DestinationService,
    state: FSMContext,
) -> None:
    parts = (callback.data or "").split(":")
    draft_id = _parse_positive_int(parts[2]) if len(parts) == 4 else None
    token = parts[3] if len(parts) == 4 else ""
    data = await state.get_data()
    if (
        await state.get_state() != MessageStudioStates.selecting_destinations.state
        or draft_id is None
        or not _HEX_TOKEN_RE.fullmatch(token)
        or data.get("draft_id") != draft_id
        or data.get("publish_batch_token") != token
    ):
        await callback.answer("مرحله زمان‌بندی منقضی یا نامعتبر است.", show_alert=True)
        return
    selected = data.get("selected_destinations")
    if (
        not isinstance(selected, list)
        or not selected
        or any(type(value) is not int or value <= 0 for value in selected)
    ):
        await callback.answer("ابتدا حداقل یک مقصد را انتخاب کن.", show_alert=True)
        return
    if await studio_service.get_draft(actor, draft_id) is None:
        await callback.answer("پیش‌نویس پیدا نشد.", show_alert=True)
        return
    active_ids = {
        item.id for item in await destination_service.list_destinations() if item.is_active
    }
    if any(value not in active_ids for value in selected):
        await callback.answer("یکی از مقصدها غیرفعال شده؛ دوباره انتخاب کن.", show_alert=True)
        return
    await state.set_state(MessageStudioStates.waiting_schedule_delay)
    await state.update_data(
        schedule_draft_id=draft_id,
        schedule_destination_ids=list(dict.fromkeys(selected)),
    )
    await callback.answer()
    if callback.message is not None:
        await callback.message.edit_text(
            "🕒 چند وقت دیگر پیام منتشر شود؟\n\n"
            "مثال: ۲ روز ۳ ساعت ۲۰ دقیقه\n"
            "یا: ۱ ماه\n"
            "می‌توانی روز، ساعت، دقیقه و ثانیه را با هم ترکیب کنی؛ "
            "حداکثر زمان مجاز یک سال است.",
            reply_markup=cancel_step_keyboard(draft_id),
        )


@router.message(StateFilter(MessageStudioStates.waiting_schedule_delay), F.text)
async def receive_schedule_delay(
    message: Message,
    actor: UserIdentity,
    studio_service: MessageStudioService,
    scheduled_publish_service: ScheduledPublishService,
    state: FSMContext,
) -> None:
    data = await state.get_data()
    draft_id = data.get("schedule_draft_id")
    destination_ids = data.get("schedule_destination_ids")
    if (
        type(draft_id) is not int
        or draft_id <= 0
        or not isinstance(destination_ids, list)
        or not destination_ids
    ):
        await state.clear()
        await message.answer("مرحله زمان‌بندی منقضی شده است؛ دوباره انتشار را شروع کن.")
        return
    delay_seconds = _parse_schedule_delay(message.text or "")
    if delay_seconds is None:
        await message.answer(
            "زمان را متوجه نشدم. نمونه درست: ۲ روز ۳ ساعت ۲۰ دقیقه یا ۱ ماه.",
            reply_markup=cancel_step_keyboard(draft_id),
        )
        return
    run_at = datetime.now(UTC) + timedelta(seconds=delay_seconds)
    try:
        scheduled = await scheduled_publish_service.schedule(
            actor,
            draft_id=draft_id,
            destination_ids=destination_ids,
            run_at=run_at,
        )
        draft = await studio_service.get_draft(actor, draft_id)
    except ValidationError as exc:
        await message.answer(f"❌ {escape(str(exc))}")
        return
    await state.set_state(MessageStudioStates.editing_hub)
    await state.update_data(
        draft_id=draft_id,
        selected_destinations=[],
        publish_batch_token=None,
    )
    await message.answer(
        f"✅ پیام #{scheduled.draft_id} زمان‌بندی شد.\n"
        f"تعداد مقصدها: {scheduled.destination_count}\n"
        f"زمان انتشار: {run_at.strftime('%Y-%m-%d %H:%M:%S')} UTC"
    )
    if draft is not None:
        await _show_editor(message, draft, state)


@router.callback_query(F.data.startswith("studio:toggle_dest:"))
async def toggle_destination_selection_callback(
    callback: CallbackQuery,
    actor: UserIdentity,
    studio_service: MessageStudioService,
    destination_service: DestinationService,
    state: FSMContext,
) -> None:
    current_state = await state.get_state()
    if current_state != MessageStudioStates.selecting_destinations.state:
        await callback.answer("این درخواست منقضی یا خارج از مرحله انتشار است.", show_alert=True)
        return

    parts = (callback.data or "").split(":")
    draft_id = _parse_positive_int(parts[2]) if len(parts) == 5 else None
    dest_id = _parse_positive_int(parts[3]) if len(parts) == 5 else None
    callback_token = parts[4] if len(parts) == 5 else ""
    if draft_id is None or dest_id is None or not _HEX_TOKEN_RE.fullmatch(callback_token):
        await callback.answer("درخواست انتخاب مقصد نامعتبر است.", show_alert=True)
        return

    fsm_data = await state.get_data()
    batch_token = fsm_data.get("publish_batch_token")
    if (
        fsm_data.get("draft_id") != draft_id
        or not isinstance(batch_token, str)
        or not _HEX_TOKEN_RE.fullmatch(batch_token)
        or callback_token != batch_token
    ):
        await callback.answer("نشست انتخاب مقصد منقضی یا نامعتبر است.", show_alert=True)
        return

    if await studio_service.get_draft(actor, draft_id) is None:
        await callback.answer("پیش‌نویس پیدا نشد یا دسترسی به آن مجاز نیست.", show_alert=True)
        return

    destinations = [d for d in await destination_service.list_destinations() if d.is_active]
    active_ids = {d.id for d in destinations}
    if dest_id not in active_ids:
        await callback.answer("این مقصد فعال نیست یا در دسترس نمی‌باشد.", show_alert=True)
        return

    raw_selected = fsm_data.get("selected_destinations")
    if not isinstance(raw_selected, list) or any(
        type(value) is not int or value <= 0 for value in raw_selected
    ):
        await callback.answer(
            "وضعیت انتخاب مقصد نامعتبر است؛ دوباره وارد مرحله انتشار شو.",
            show_alert=True,
        )
        return
    if any(value not in active_ids for value in raw_selected):
        await callback.answer(
            "یکی از مقصدهای انتخاب‌شده دیگر فعال نیست؛ دوباره انتخاب کن.",
            show_alert=True,
        )
        return

    selected = set(raw_selected)
    if dest_id in selected:
        selected.remove(dest_id)
    else:
        selected.add(dest_id)

    await state.update_data(selected_destinations=sorted(selected))
    await callback.answer()
    if callback.message is not None:
        await callback.message.edit_reply_markup(
            reply_markup=destination_picker_keyboard(draft_id, destinations, selected, batch_token)
        )


@router.callback_query(F.data.startswith("studio:publish_exec:"))
async def publish_execute_callback(
    callback: CallbackQuery,
    actor: UserIdentity,
    studio_service: MessageStudioService,
    destination_service: DestinationService,
    publishing_service: PublishingService,
    state: FSMContext,
) -> None:
    current_state = await state.get_state()
    if current_state != MessageStudioStates.selecting_destinations.state:
        await callback.answer("این درخواست انتشار منقضی یا قبلاً اجرا شده است.", show_alert=True)
        return

    parts = (callback.data or "").split(":")
    draft_id = _parse_positive_int(parts[2]) if len(parts) == 4 else None
    batch_token = parts[3] if len(parts) == 4 else ""
    if draft_id is None or not _HEX_TOKEN_RE.fullmatch(batch_token) or callback.bot is None:
        await callback.answer("درخواست انتشار نامعتبر است.", show_alert=True)
        return

    fsm_data = await state.get_data()
    if fsm_data.get("draft_id") != draft_id or fsm_data.get("publish_batch_token") != batch_token:
        await callback.answer("شناسه دسته انتشار منقضی یا دست‌کاری شده است.", show_alert=True)
        return

    if await studio_service.get_draft(actor, draft_id) is None:
        await callback.answer("پیش‌نویس پیدا نشد یا دسترسی به آن مجاز نیست.", show_alert=True)
        return

    raw_selected = fsm_data.get("selected_destinations")
    if (
        not isinstance(raw_selected, list)
        or not raw_selected
        or any(type(value) is not int or value <= 0 for value in raw_selected)
    ):
        await callback.answer("حداقل یک مقصد معتبر انتخاب کن.", show_alert=True)
        return

    selected = list(dict.fromkeys(raw_selected))
    active_destinations = [d for d in await destination_service.list_destinations() if d.is_active]
    active_ids = {d.id for d in active_destinations}
    if any(dest_id not in active_ids for dest_id in selected):
        cleaned = {dest_id for dest_id in selected if dest_id in active_ids}
        await state.update_data(selected_destinations=sorted(cleaned))
        if callback.message is not None:
            await callback.message.edit_reply_markup(
                reply_markup=destination_picker_keyboard(
                    draft_id, active_destinations, cleaned, batch_token
                )
            )
        await callback.answer(
            "برخی مقصدهای انتخاب‌شده دیگر فعال نیستند؛ لطفاً فهرست را دوباره بررسی کن.",
            show_alert=True,
        )
        return

    # Acknowledge before the network-bound publishing loop so Telegram does not
    # keep the callback spinner open and a late callback.answer cannot hide the result.
    try:
        await callback.answer("در حال انتشار؛ نتیجه پس از اتمام نمایش داده می‌شود.")
    except TelegramAPIError:
        # An expired callback query must not prevent the durable publish operation.
        logger.warning("Could not acknowledge publish callback before execution", exc_info=True)
    try:
        result = await publishing_service.publish_draft(
            callback.bot,
            actor=actor,
            draft_id=draft_id,
            destination_ids=selected,
            batch_key=f"p{draft_id}_{batch_token}",
        )
    except ValidationError as exc:
        if callback.message is not None:
            await callback.message.answer(f"❌ {escape(str(exc))}", parse_mode="HTML")
        return

    await state.set_state(MessageStudioStates.editing_hub)
    await state.update_data(
        draft_id=draft_id,
        selected_destinations=[],
        publish_batch_token=None,
    )
    report = _format_batch_result(result)
    if callback.message is not None:
        try:
            await callback.message.edit_text(
                report,
                reply_markup=cancel_step_keyboard(draft_id),
                parse_mode="HTML",
            )
        except TelegramAPIError:
            # The publish result is already persisted; send it as a new message when
            # the original callback message cannot be edited.
            await callback.message.answer(
                report,
                reply_markup=cancel_step_keyboard(draft_id),
                parse_mode="HTML",
            )


@router.callback_query(F.data == "studio:noop")
async def studio_noop_callback(callback: CallbackQuery) -> None:
    await callback.answer()
