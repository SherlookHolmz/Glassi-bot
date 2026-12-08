from html import escape

from aiogram import F, Router
from aiogram.enums import ChatType
from aiogram.filters import Command, CommandObject, StateFilter
from aiogram.types import CallbackQuery, Message, ReplyKeyboardRemove

from app.bot.keyboards.destinations import (
    CHANNEL_REQUEST_ID,
    GROUP_REQUEST_ID,
    destination_list,
    destination_selector,
)
from app.bot.keyboards.main_menu import back_to_menu
from app.services.destinations import DestinationError, DestinationInfo, DestinationService
from app.services.users import UserIdentity

router = Router(name="destinations")


def _format_destination(item: DestinationInfo) -> str:
    kind = {
        "channel": "کانال",
        "group": "گروه",
        "supergroup": "سوپرگروه",
    }.get(item.chat_type, item.chat_type)
    status = "فعال" if item.is_active else "غیرفعال"
    username = f"@{item.username}" if item.username else "بدون نام کاربری"
    topic = f" · Topic ID: {item.message_thread_id}" if item.message_thread_id else ""
    return (
        f"<b><code>{escape(item.title)}</code></b>\n"
        f"نوع: {kind}\n"
        f"شناسه: <code>{item.chat_id}</code>\n"
        f"{escape(username)}{escape(topic)}\n"
        f"وضعیت: {status}"
    )


async def _render_destinations(
    event: Message | CallbackQuery,
    service: DestinationService,
) -> None:
    items = await service.list_destinations()
    if not items:
        text = "هنوز مقصدی ثبت نشده است. از گزینه «افزودن مقصد» استفاده کن."
    else:
        active = sum(item.is_active for item in items)
        text = (
            f"<b>مقصدهای ثبت‌شده: {len(items)}</b>\n"
            f"فعال: {active} · غیرفعال: {len(items) - active}\n\n"
            "برای فعال/غیرفعال‌کردن هر مقصد، دکمه آن را بزن."
        )
    if isinstance(event, Message):
        await event.answer(
            text,
            reply_markup=destination_list(items) if items else back_to_menu(),
            parse_mode="HTML",
        )
    elif event.message is not None:
        await event.message.edit_text(
            text,
            reply_markup=destination_list(items) if items else back_to_menu(),
            parse_mode="HTML",
        )


async def _show_selector(message: Message) -> None:
    await message.answer(
        "برای ثبت مقصد، ابتدا ربات باید در آن کانال یا گروه عضو و ادمین باشد.\n"
        "از انتخابگر تلگرام استفاده کن؛ اگر کلاینتت از انتخابگر پشتیبانی نمی‌کند، "
        "دستور /add_destination CHAT_ID [THREAD_ID] را وارد کن.",
        reply_markup=destination_selector(),
    )


async def _add_destination(
    message: Message,
    service: DestinationService,
    actor: UserIdentity,
    chat_id: int,
    message_thread_id: int | None = None,
) -> None:
    try:
        destination = await service.add_chat(
            message.bot,
            added_by_user_id=actor.id,
            chat_id=chat_id,
            message_thread_id=message_thread_id,
        )
    except DestinationError as exc:
        await message.answer(str(exc), reply_markup=ReplyKeyboardRemove())
        return
    await message.answer(
        "✅ مقصد با موفقیت ثبت و دسترسی ارسال آن بررسی شد.\n\n" + _format_destination(destination),
        reply_markup=ReplyKeyboardRemove(),
        parse_mode="HTML",
    )


@router.message(Command("destinations"))
async def destinations_command(
    message: Message,
    destination_service: DestinationService,
) -> None:
    await _render_destinations(message, destination_service)


@router.callback_query(F.data == "menu:destinations")
async def destinations_callback(
    callback: CallbackQuery,
    destination_service: DestinationService,
) -> None:
    await callback.answer()
    await _render_destinations(callback, destination_service)


@router.message(Command("add_destination"))
async def add_destination_command(
    message: Message,
    command: CommandObject,
    actor: UserIdentity,
    destination_service: DestinationService,
) -> None:
    raw = (command.args or "").strip()
    if not raw:
        await _show_selector(message)
        return
    parts = raw.split()
    raw_chat_id = parts[0] if parts else ""
    valid_chat_id = raw_chat_id.isdecimal() or (
        raw_chat_id.startswith("-") and raw_chat_id[1:].isdecimal()
    )
    if len(parts) not in {1, 2} or not valid_chat_id:
        await message.answer("فرمت صحیح: /add_destination CHAT_ID [THREAD_ID]")
        return
    chat_id = int(raw_chat_id)
    if chat_id == 0:
        await message.answer("شناسه چت معتبر نیست.")
        return

    message_thread_id = None
    if len(parts) == 2:
        if not parts[1].isdecimal() or int(parts[1]) <= 0:
            await message.answer("شناسه Topic باید عددی مثبت باشد.")
            return
        message_thread_id = int(parts[1])
    await _add_destination(message, destination_service, actor, chat_id, message_thread_id)


@router.callback_query(F.data == "menu:add_destination")
async def add_destination_callback(callback: CallbackQuery) -> None:
    await callback.answer()
    if isinstance(callback.message, Message):
        await _show_selector(callback.message)


@router.message(F.chat_shared)
async def chat_shared_handler(
    message: Message,
    actor: UserIdentity,
    destination_service: DestinationService,
) -> None:
    if message.chat.type != ChatType.PRIVATE or message.chat_shared is None:
        return
    if message.chat_shared.request_id not in {CHANNEL_REQUEST_ID, GROUP_REQUEST_ID}:
        await message.answer("درخواست انتخاب مقصد معتبر نیست.")
        return
    await _add_destination(
        message,
        destination_service,
        actor,
        message.chat_shared.chat_id,
    )


@router.message(StateFilter(None), F.text == "لغو")
async def cancel_destination_selector(message: Message) -> None:
    await message.answer("عملیات افزودن مقصد لغو شد.", reply_markup=ReplyKeyboardRemove())


@router.callback_query(F.data.startswith("destination:set-active:"))
async def toggle_destination_callback(
    callback: CallbackQuery,
    destination_service: DestinationService,
) -> None:
    parts = (callback.data or "").split(":")
    if len(parts) != 4 or not parts[2].isdecimal() or parts[3] not in {"0", "1"}:
        await callback.answer("درخواست تغییر وضعیت مقصد معتبر نیست.", show_alert=True)
        return
    destination_id = int(parts[2])
    active = parts[3] == "1"
    try:
        item = await destination_service.set_active(
            destination_id,
            active=active,
            bot=callback.bot if active else None,
        )
    except DestinationError as exc:
        await callback.answer(str(exc), show_alert=True)
        return
    if item is None:
        await callback.answer("مقصد پیدا نشد.", show_alert=True)
        return
    await callback.answer("وضعیت مقصد تغییر کرد.")
    if callback.message is not None:
        items = await destination_service.list_destinations()
        active_count = sum(destination.is_active for destination in items)
        text = (
            f"<b>مقصدهای ثبت‌شده: {len(items)}</b>\n"
            f"فعال: {active_count} · غیرفعال: {len(items) - active_count}\n\n"
            "برای فعال/غیرفعال‌کردن هر مقصد، دکمه آن را بزن."
        )
        await callback.message.edit_text(
            text,
            reply_markup=destination_list(items),
            parse_mode="HTML",
        )
