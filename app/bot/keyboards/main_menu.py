from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from app.db.models import UserRole
from app.services.users import UserIdentity


def main_menu(actor: UserIdentity) -> InlineKeyboardMarkup:
    rows = [
        [InlineKeyboardButton(text="✍️ ساخت و مدیریت پیام‌ها", callback_data="menu:studio")],
        [
            InlineKeyboardButton(
                text="📣 کانال‌ها و مقصدهای انتشار",
                callback_data="menu:destinations",
            )
        ],
        [InlineKeyboardButton(text="🎁 قرعه‌کشی کانال", callback_data="menu:raffle")],
        [InlineKeyboardButton(text="⚙️ تنظیمات و راهنما", callback_data="menu:more")],
    ]
    return InlineKeyboardMarkup(inline_keyboard=rows)


def more_menu(actor: UserIdentity) -> InlineKeyboardMarkup:
    rows = []
    if actor.role == UserRole.OWNER:
        rows.append([InlineKeyboardButton(text="👥 مدیریت مدیران", callback_data="menu:admins")])
    rows.extend(
        [
            [InlineKeyboardButton(text="🌐 تغییر زبان", callback_data="menu:language")],
            [InlineKeyboardButton(text="ℹ️ راهنمای استفاده", callback_data="menu:help")],
            [InlineKeyboardButton(text="⬅️ منوی اصلی", callback_data="menu:home")],
        ]
    )
    return InlineKeyboardMarkup(inline_keyboard=rows)


def back_to_menu() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text="⬅️ منوی اصلی", callback_data="menu:home")]]
    )
