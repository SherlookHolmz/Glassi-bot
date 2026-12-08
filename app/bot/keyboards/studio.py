from __future__ import annotations

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from app.db.models.message_draft import TemplateKind
from app.services.destinations import DestinationInfo
from app.services.studio import DraftInfo, TemplateInfo


def studio_entry_keyboard(drafts: list[DraftInfo]) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = [
        [InlineKeyboardButton(text="➕ ساخت پیام جدید", callback_data="studio:new:none")],
        [InlineKeyboardButton(text="📂 قالب‌های ذخیره‌شده من", callback_data="studio:tpl_list:0")],
    ]
    for draft in drafts[:5]:
        if draft.is_corrupt:
            rows.append(
                [
                    InlineKeyboardButton(
                        text=f"⚠️ پیش‌نویس #{draft.id} · نیازمند بررسی",
                        callback_data=f"studio:archive:{draft.id}",
                    )
                ]
            )
            continue
        badge = "✅" if draft.status.value == "published" else "📝"
        rows.append(
            [
                InlineKeyboardButton(
                    text=f"{badge} ادامه پیام #{draft.id} · {draft.title[:28]}",
                    callback_data=f"studio:open:{draft.id}",
                )
            ]
        )
    rows.append([InlineKeyboardButton(text="⬅️ منوی اصلی", callback_data="menu:home")])
    return InlineKeyboardMarkup(inline_keyboard=rows)
