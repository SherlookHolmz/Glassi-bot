from html import escape

from aiogram import F, Router
from aiogram.filters import Command, CommandStart, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from app.bot.keyboards.main_menu import back_to_menu, main_menu
from app.db.models import UserRole
from app.i18n import set_language_context
from app.services.users import UserIdentity, UserService

router = Router(name="start")


def welcome_text(actor: UserIdentity) -> str:
    label = "مالک" if actor.role == UserRole.OWNER else "مدیر"
    return (
        f"سلام {escape(actor.first_name or 'دوست من')}! 👋\n"
        f"به <b>Glassi Bot</b> خوش آمدی.\n"
        f"نقش شما: {label}\n\n"
        "از منوی زیر برای ساخت پیام و مدیریت مقصدهای انتشار استفاده کن."
    )


def help_text(actor: UserIdentity) -> str:
    text = (
        "<b>راهنمای Glassi Bot</b>\n\n"
        "/start — منوی اصلی\n"
        "/studio — استودیو ساخت پیام\n"
        "/language — انتخاب زبان ربات\n"
        "/cancel — لغو مرحله فعلی و بازگشت به منوی اصلی\n"
        "/destinations — فهرست مقصدها\n"
        "/add_destination — افزودن مقصد با انتخابگر تلگرام\n"
        "/add_destination CHAT_ID [THREAD_ID] — افزودن مقصد یا Topic\n"
    )
    if actor.role == UserRole.OWNER:
        text += (
            "\nدستورات مالک:\n"
            "/admins — فهرست مدیران\n"
            "/admin_add USER_ID — افزودن مدیر\n"
            "/admin_remove USER_ID — غیرفعال‌کردن مدیر"
        )
    return text


def language_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="🇮🇷 فارسی", callback_data="language:set:fa"),
                InlineKeyboardButton(text="🇬🇧 English", callback_data="language:set:en"),
            ],
            [InlineKeyboardButton(text="⬅️ منوی اصلی", callback_data="menu:home")],
        ]
    )


def language_text() -> str:
    return "<b>🌐 زبان ربات</b>\nزبان موردنظر را انتخاب کن:"


@router.message(StateFilter("*"), CommandStart())
async def start_handler(
    message: Message,
    actor: UserIdentity,
    state: FSMContext | None = None,
) -> None:
    if state is not None:
        await state.clear()
    await message.answer(
        welcome_text(actor),
        reply_markup=main_menu(actor),
        parse_mode="HTML",
    )


@router.message(StateFilter("*"), Command("cancel"))
async def cancel_handler(
    message: Message,
    actor: UserIdentity,
    state: FSMContext | None = None,
) -> None:
    if state is not None:
        await state.clear()
    await message.answer(
        welcome_text(actor),
        reply_markup=main_menu(actor),
        parse_mode="HTML",
    )


@router.message(Command("help"))
async def help_message_handler(message: Message, actor: UserIdentity) -> None:
    await message.answer(
        help_text(actor),
        reply_markup=back_to_menu(),
        parse_mode="HTML",
    )


@router.callback_query(F.data == "menu:help")
async def help_callback_handler(callback: CallbackQuery, actor: UserIdentity) -> None:
    await callback.answer()
    if callback.message is not None:
        await callback.message.answer(
            help_text(actor),
            reply_markup=back_to_menu(),
            parse_mode="HTML",
        )


@router.message(Command("language"))
async def language_command_handler(message: Message) -> None:
    await message.answer(language_text(), reply_markup=language_keyboard(), parse_mode="HTML")


@router.callback_query(F.data == "menu:language")
async def language_menu_callback(callback: CallbackQuery) -> None:
    await callback.answer()
    if callback.message is not None:
        await callback.message.edit_text(
            language_text(),
            reply_markup=language_keyboard(),
            parse_mode="HTML",
        )


@router.callback_query(F.data.startswith("language:set:"))
async def set_language_callback(
    callback: CallbackQuery,
    actor: UserIdentity,
    user_service: UserService,
) -> None:
    language = (callback.data or "").rsplit(":", 1)[-1]
    if language not in {"fa", "en"}:
        await callback.answer("درخواست انتخاب زبان معتبر نیست.", show_alert=True)
        return

    updated = await user_service.set_language(actor.telegram_user_id, language)
    set_language_context(updated.language, updated.telegram_user_id)
    await callback.answer("زبان با موفقیت تغییر کرد.")
    if callback.message is not None:
        await callback.message.edit_text(
            welcome_text(updated),
            reply_markup=main_menu(updated),
            parse_mode="HTML",
        )


@router.callback_query(StateFilter("*"), F.data == "menu:home")
async def home_callback(
    callback: CallbackQuery,
    actor: UserIdentity,
    state: FSMContext | None = None,
) -> None:
    await callback.answer()
    if state is not None:
        await state.clear()
    if callback.message is not None:
        await callback.message.edit_text(
            welcome_text(actor),
            reply_markup=main_menu(actor),
            parse_mode="HTML",
        )
