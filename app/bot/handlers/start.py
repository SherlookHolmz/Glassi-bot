from html import escape

from aiogram import F, Router
from aiogram.filters import Command, CommandStart, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from app.bot.keyboards.main_menu import back_to_menu, main_menu, more_menu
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
        "از منوی زیر فقط یکی از سه بخش اصلی را انتخاب کن:\n"
        "• ساخت پیام: متن، عکس، دکمه و انتشار\n"
        "• کانال‌ها: افزودن و مدیریت مقصدهای انتشار\n"
        "• تنظیمات: زبان، مدیران و راهنما"
    )


def help_text(actor: UserIdentity) -> str:
    text = (
        "<b>راهنمای سریع Glassi Bot</b>\n\n"
        "<b>۱. ساخت پیام</b>\n"
        "پیام جدید بساز، متن و رسانه را اضافه کن، دکمه شیشه‌ای لینک‌دار بساز، "
        "پیش‌نمایش را ببین و در کانال منتشر کن.\n\n"
        "<b>۲. کانال‌ها و مقصدها</b>\n"
        "کانال یا گروه را اضافه کن و هر زمان خواستی فعال یا غیرفعالش کن. "
        "ربات باید در مقصد دسترسی لازم برای ارسال داشته باشد.\n\n"
        "<b>۳. تنظیمات</b>\n"
        "زبان ربات و راهنمای استفاده از این بخش در دسترس است.\n\n"
        "<b>دستورات سریع</b>\n"
        "/start — منوی اصلی\n"
        "/studio — ساخت و مدیریت پیام\n"
        "/destinations — مدیریت مقصدها\n"
        "/add_destination — افزودن مقصد\n"
        "/cancel — لغو مرحله فعلی"
    )
    if actor.role == UserRole.OWNER:
        text += (
            "\n\n<b>مدیریت مدیران (فقط مالک)</b>\n"
            "/admins — فهرست مدیران\n"
            "/admin_add USER_ID — افزودن مدیر\n"
            "/admin_remove USER_ID — غیرفعال‌کردن مدیر"
        )
    return text
