from __future__ import annotations

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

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
    return InlineKeyboardMarkup(inline_keyboard=rows)def draft_editor_keyboard(draft: DraftInfo) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="✍️ ویرایش متن و عکس",
                    callback_data=f"studio:content:{draft.id}",
                )
            ],
            [
                InlineKeyboardButton(
                    text="👁 پیش‌نمایش", callback_data=f"studio:preview:{draft.id}"
                ),
                InlineKeyboardButton(
                    text="🚀 انتشار", callback_data=f"studio:publish_menu:{draft.id}"
                ),
            ],
            [
                InlineKeyboardButton(
                    text="⚙️ تنظیمات و امکانات بیشتر",
                    callback_data=f"studio:options:{draft.id}",
                )
            ],
            [
                InlineKeyboardButton(
                    text="📚 پیام‌های من", callback_data="menu:studio"
                ),
                InlineKeyboardButton(text="⬅️ منوی اصلی", callback_data="menu:home"),
            ],
        ]
    )


def draft_content_keyboard(draft_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="✍️ نوشتن یا ویرایش متن",
                    callback_data=f"studio:edit_text:{draft_id}",
                )
            ],
            [
                InlineKeyboardButton(
                    text="🖼 افزودن یا تغییر عکس",
                    callback_data=f"studio:media:{draft_id}",
                )
            ],
            [
                InlineKeyboardButton(
                    text="🔗 ساخت دکمه شیشه‌ای لینک‌دار",
                    callback_data=f"studio:buttons:{draft_id}",
                )
            ],
            [
                InlineKeyboardButton(
                    text="⬅️ بازگشت", callback_data=f"studio:open:{draft_id}"
                )
            ],
        ]
    )


def draft_options_keyboard(draft: DraftInfo) -> InlineKeyboardMarkup:
    silent_label = "🔕 اعلان خاموش: روشن" if draft.disable_notification else "🔔 اعلان خاموش: خاموش"
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=silent_label,
                    callback_data=f"studio:opt:silent:{draft.id}",
                )
            ],
            [
                InlineKeyboardButton(
                    text="🏷 تغییر نام پیام", callback_data=f"studio:rename:{draft.id}"
                ),
                InlineKeyboardButton(
                    text="💾 ذخیره قالب", callback_data=f"studio:tpl_save:{draft.id}"
                ),
            ],
            [
                InlineKeyboardButton(
                    text="📂 استفاده از قالب من",
                    callback_data=f"studio:tpl_list:{draft.id}",
                )
            ],
            [
                InlineKeyboardButton(
                    text="🗑 حذف از پیش‌نویس‌ها",
                    callback_data=f"studio:archive:{draft.id}",
                )
            ],
            [
                InlineKeyboardButton(
                    text="⬅️ بازگشت", callback_data=f"studio:open:{draft.id}"
                )
            ],
        ]
    )
