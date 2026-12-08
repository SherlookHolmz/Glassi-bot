from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from app.db.models import UserRole
from app.services.users import UserIdentity


def main_menu(actor: UserIdentity) -> InlineKeyboardMarkup:
    rows = [
        [InlineKeyboardButton(text="✨ ساخت پیام", callback_data="menu:studio")],
        [
            InlineKeyboardButton(text="📢 مقصدهای من", callback_data="menu:destinations"),
            InlineKeyboardButton(text="➕ افزودن مقصد", callback_data="menu:add_destination"),
        ],
    ]
    if actor.role == UserRole.OWNER:
        rows.append([InlineKeyboardButton(text="👥 مدیریت مدیران", callback_data="menu:admins")])
    rows.append([InlineKeyboardButton(text="🌐 انتخاب زبان", callback_data="menu:language")])
    rows.append([InlineKeyboardButton(text="ℹ️ راهنما", callback_data="menu:help")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def back_to_menu() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text="⬅️ منوی اصلی", callback_data="menu:home")]]
    )
