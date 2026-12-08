from aiogram.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    KeyboardButtonRequestChat,
    ReplyKeyboardMarkup,
)

from app.services.destinations import DestinationInfo

CHANNEL_REQUEST_ID = 21_301
GROUP_REQUEST_ID = 21_302


def destination_selector() -> ReplyKeyboardMarkup:
    """Chat selection is available in private chats on compatible Telegram clients."""
    return ReplyKeyboardMarkup(
        keyboard=[
            [
                KeyboardButton(
                    text="📢 انتخاب کانال",
                    request_chat=KeyboardButtonRequestChat(
                        request_id=CHANNEL_REQUEST_ID,
                        chat_is_channel=True,
                        bot_is_member=True,
                        request_title=True,
                        request_username=True,
                    ),
                )
            ],
            [
                KeyboardButton(
                    text="👥 انتخاب گروه/سوپرگروه",
                    request_chat=KeyboardButtonRequestChat(
                        request_id=GROUP_REQUEST_ID,
                        chat_is_channel=False,
                        bot_is_member=True,
                        request_title=True,
                        request_username=True,
                    ),
                )
            ],
            [KeyboardButton(text="لغو")],
        ],
        resize_keyboard=True,
        one_time_keyboard=True,
        input_field_placeholder="کانال یا گروهی را انتخاب کن",
    )


def destination_list(items: list[DestinationInfo]) -> InlineKeyboardMarkup:
    rows = []
    for item in items:
        status = "🟢" if item.is_active else "⚪"
        kind = {
            "channel": "کانال",
            "group": "گروه",
            "supergroup": "سوپرگروه",
        }.get(item.chat_type, item.chat_type)
        action = "غیرفعال‌کردن" if item.is_active else "فعال‌سازی"
        label = f"{status} {item.title[:28]} · {kind} · {action}"
        rows.append(
            [
                InlineKeyboardButton(
                    text=label[:60],
                    callback_data=f"destination:set-active:{item.id}:{0 if item.is_active else 1}",
                )
            ]
        )
    rows.append(
        [
            InlineKeyboardButton(
                text="➕ افزودن کانال یا گروه",
                callback_data="menu:add_destination",
            )
        ]
    )
    rows.append([InlineKeyboardButton(text="⬅️ منوی اصلی", callback_data="menu:home")])
    return InlineKeyboardMarkup(inline_keyboard=rows)
