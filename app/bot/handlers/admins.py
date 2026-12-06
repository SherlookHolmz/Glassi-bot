from html import escape

from aiogram import F, Router
from aiogram.filters import Command, CommandObject
from aiogram.types import CallbackQuery, Message

from app.bot.keyboards.main_menu import back_to_menu
from app.db.models import UserRole
from app.services.users import UserIdentity, UserService

router = Router(name="admins")
MAX_TELEGRAM_USER_ID = 4_503_599_627_370_495


def _owner_only(actor: UserIdentity) -> bool:
    return actor.role == UserRole.OWNER


async def _render_admins(event: Message | CallbackQuery, user_service: UserService) -> None:
    admins = await user_service.list_admins()
    if not admins:
        body = "هنوز مدیری ثبت نشده است."
    else:
        lines = [
            f"• {escape(admin.first_name or 'Admin')} — <code>{admin.telegram_user_id}</code>"
            for admin in admins
        ]
        body = "\n".join(lines)
    text = (
        "<b>مدیران فعال</b>\n"
        f"{body}\n\n"
        "افزودن: /admin_add USER_ID\n"
        "غیرفعال‌کردن: /admin_remove USER_ID"
    )
    if isinstance(event, Message):
        await event.answer(text, reply_markup=back_to_menu(), parse_mode="HTML")
    elif event.message is not None:
        await event.message.edit_text(text, reply_markup=back_to_menu(), parse_mode="HTML")


@router.message(Command("admins"))
async def admins_command(
    message: Message,
    actor: UserIdentity,
    user_service: UserService,
) -> None:
    if not _owner_only(actor):
        await message.answer("فقط مالک می‌تواند مدیران را مدیریت کند.")
        return
    await _render_admins(message, user_service)


@router.callback_query(F.data == "menu:admins")
async def admins_callback(
    callback: CallbackQuery,
    actor: UserIdentity,
    user_service: UserService,
) -> None:
    if not _owner_only(actor):
        await callback.answer("فقط مالک به این بخش دسترسی دارد.", show_alert=True)
        return
    await callback.answer()
    await _render_admins(callback, user_service)


@router.message(Command("admin_add"))
async def add_admin_command(
    message: Message,
    command: CommandObject,
    actor: UserIdentity,
    user_service: UserService,
) -> None:
    if not _owner_only(actor):
        await message.answer("فقط مالک می‌تواند مدیر جدید اضافه کند.")
        return
    raw_id = (command.args or "").strip()
    if not raw_id.isdecimal():
        await message.answer("فرمت صحیح: /admin_add USER_ID")
        return
    user_id = int(raw_id)
    if not 0 < user_id <= MAX_TELEGRAM_USER_ID:
        await message.answer("شناسه تلگرام خارج از محدوده معتبر است.")
        return
    try:
        changed = await user_service.add_admin(user_id, added_by_user_id=actor.id)
    except ValueError as exc:
        await message.answer(str(exc))
        return
    result = "به مدیران اضافه شد." if changed else "این کاربر از قبل مدیر فعال است."
    await message.answer(f"مدیر {user_id}: {result}")


@router.message(Command("admin_remove"))
async def remove_admin_command(
    message: Message,
    command: CommandObject,
    actor: UserIdentity,
    user_service: UserService,
) -> None:
    if not _owner_only(actor):
        await message.answer("فقط مالک می‌تواند مدیران را غیرفعال کند.")
        return
    raw_id = (command.args or "").strip()
    if not raw_id.isdecimal():
        await message.answer("فرمت صحیح: /admin_remove USER_ID")
        return
    user_id = int(raw_id)
    if not 0 < user_id <= MAX_TELEGRAM_USER_ID:
        await message.answer("شناسه تلگرام خارج از محدوده معتبر است.")
        return
    try:
        removed = await user_service.remove_admin(user_id)
    except ValueError as exc:
        await message.answer(str(exc))
        return
    if removed:
        await message.answer(f"دسترسی مدیر {user_id} غیرفعال شد.")
    else:
        await message.answer("مدیر فعال با این شناسه پیدا نشد.")
