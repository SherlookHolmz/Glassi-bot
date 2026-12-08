import pytest
from aiogram.methods import SendMessage
from aiogram.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    ReplyKeyboardMarkup,
)

from app.i18n import (
    I18nRequestMiddleware,
    _translate_markup,
    detect_language,
    reset_language_context,
    set_language_context,
    translate_text,
)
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


def test_translation_does_not_rewrite_user_supplied_phrases():
    # These phrases can legitimately appear in destination names, draft titles,
    # captions, and message bodies. They must not be translated in isolation.
    for source in ("کانال اختصاصی من", "فعال", "غیرفعال", "گروه دوستان"):
        assert translate_text(source, "en") == source
    assert translate_text("استودیو ساخت پیام", "en") == "Message Studio"
    assert translate_text("<code>استودیو ساخت پیام</code>", "en") == (
        "<code>استودیو ساخت پیام</code>"
    )


def test_keyboard_translation_changes_labels_but_preserves_callback_data():
    markup = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="✨ ساخت پیام", callback_data="menu:studio")],
            [InlineKeyboardButton(text="لغو", callback_data="destination:cancel")],
        ]
    )
    tokens = set_language_context("en", 101)
    try:
        translated = _translate_markup(markup)
    finally:
        reset_language_context(tokens)
    assert translated.inline_keyboard[0][0].text == "✨ Create message"
    assert translated.inline_keyboard[0][0].callback_data == "menu:studio"
    assert translated.inline_keyboard[1][0].text == "Cancel"

    reply_markup = ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text="لغو")]],
        input_field_placeholder="کانال یا گروهی را انتخاب کن",
        resize_keyboard=True,
    )
    tokens = set_language_context("en", 101)
    try:
        translated_reply = _translate_markup(reply_markup)
    finally:
        reset_language_context(tokens)
    assert translated_reply.keyboard[0][0].text == "Cancel"
    assert translated_reply.input_field_placeholder == "Select a channel or group"


@pytest.mark.asyncio
async def test_request_middleware_translates_private_ui_but_not_channel_content():
    sent = []

    async def make_request(bot, method):
        sent.append(method)
        return None

    middleware = I18nRequestMiddleware()
    tokens = set_language_context("en", 101)
    try:
        await middleware(
            make_request,
            object(),
            SendMessage(
                chat_id=101,
                text="<b>استودیو ساخت پیام</b> <code>کانال اختصاصی</code>",
            ),
        )
        await middleware(
            make_request,
            object(),
            SendMessage(chat_id=-100123456, text="استودیو ساخت پیام"),
        )
    finally:
        reset_language_context(tokens)

    assert sent[0].text == "<b>Message Studio</b> <code>کانال اختصاصی</code>"
    assert sent[1].text == "استودیو ساخت پیام"


@pytest.mark.asyncio
async def test_user_language_is_persisted_and_rejects_unsupported_values(database):
    service = UserService(database.sessions, owner_telegram_id=101)
    owner = await service.ensure_owner()

    english = await service.set_language(owner.telegram_user_id, "en")
    assert english.language == "en"
    identity = await service.get_identity(owner.telegram_user_id)
    assert identity is not None
    assert identity.language == "en"

    persian = await service.set_language(owner.telegram_user_id, "fa")
    assert persian.language == "fa"
    with pytest.raises(ValueError, match="either 'fa' or 'en'"):
        await service.set_language(owner.telegram_user_id, "de")
