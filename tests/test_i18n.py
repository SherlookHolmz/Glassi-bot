import pytest
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from app.i18n import detect_language, translate_text
from app.services.users import UserService


def test_language_detection_prefers_persian_only_for_persian_telegram_locale():
    assert detect_language("fa") == "fa"
    assert detect_language("fa-IR") == "fa"
    assert detect_language("en") == "en"
    assert detect_language(None) == "en"


def test_translation_is_applied_only_for_english_and_keeps_html():
    source = "<b>راهنمای Glassi Bot</b>"
    assert translate_text(source, "en") == "<b>Glassi Bot Help</b>"
    assert translate_text(source, "fa") == source


def test_keyboard_labels_can_be_translated_without_changing_callback_data():
    markup = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="✨ ساخت پیام", callback_data="menu:studio")]
        ]
    )
    # The same translation table is applied by the request middleware.
    button = markup.inline_keyboard[0][0]
    assert translate_text(button.text, "en") == "✨ Create message"
    assert button.callback_data == "menu:studio"


@pytest.mark.asyncio
async def test_user_language_is_persisted_and_rejects_unsupported_values(database):
    service = UserService(database.sessions, owner_telegram_id=101)
    owner = await service.ensure_owner()

    english = await service.set_language(owner.telegram_user_id, "en")
    assert english.language == "en"
    assert (await service.get_identity(owner.telegram_user_id)).language == "en"

    persian = await service.set_language(owner.telegram_user_id, "fa")
    assert persian.language == "fa"
    with pytest.raises(ValueError, match="either 'fa' or 'en'"):
        await service.set_language(owner.telegram_user_id, "de")
