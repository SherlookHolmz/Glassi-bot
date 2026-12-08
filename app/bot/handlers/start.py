from html import escape

from aiogram import F, Router
from aiogram.filters import Command, CommandStart, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from app.bot.keyboards.main_menu import back_to_menu, main_menu
from app.db.models import UserRole
from app.services.users import UserIdentity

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
