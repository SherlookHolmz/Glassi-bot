from types import SimpleNamespace

import pytest

from app.bot.handlers.errors import unhandled_update_error

GENERIC_MESSAGE = "یک خطای داخلی رخ داد. اطلاعات خطا ثبت شد؛ لطفاً دوباره تلاش کن."


class FakeMessage:
    def __init__(self, *, should_fail=False):
        self.responses = []
        self.should_fail = should_fail

    async def answer(self, text):
        if self.should_fail:
            raise RuntimeError("Telegram send failed")
        self.responses.append(text)


class FakeCallback:
    def __init__(self, *, should_fail=False):
        self.responses = []
        self.should_fail = should_fail

    async def answer(self, text, **kwargs):
        if self.should_fail:
            raise RuntimeError("Telegram callback answer failed")
        self.responses.append((text, kwargs))


@pytest.mark.asyncio
async def test_unhandled_message_error_shows_only_generic_message(caplog):
    message = FakeMessage()
    event = SimpleNamespace(
        exception=RuntimeError("provider_secret=do-not-show"),
        update=SimpleNamespace(
            update_id=123,
            message=message,
            callback_query=None,
        ),
    )
    with caplog.at_level("ERROR"):
        handled = await unhandled_update_error(event)

    assert handled is True
    assert message.responses == [GENERIC_MESSAGE]
    assert "do-not-show" not in message.responses[0]
    assert "Unhandled Telegram update exception" in caplog.text


@pytest.mark.asyncio
async def test_unhandled_callback_error_uses_alert_and_returns_handled():
    callback = FakeCallback()
    event = SimpleNamespace(
        exception=RuntimeError("private failure detail"),
        update=SimpleNamespace(
            update_id=456,
            message=None,
            callback_query=callback,
        ),
    )

    handled = await unhandled_update_error(event)

    assert handled is True
    assert callback.responses == [(GENERIC_MESSAGE, {"show_alert": True})]


@pytest.mark.asyncio
async def test_error_handler_does_not_raise_when_user_notification_fails(caplog):
    message = FakeMessage(should_fail=True)
    event = SimpleNamespace(
        exception=RuntimeError("internal"),
        update=SimpleNamespace(
            update_id=789,
            message=message,
            callback_query=None,
        ),
    )

    with caplog.at_level("WARNING"):
        handled = await unhandled_update_error(event)

    assert handled is True
    assert "Could not notify user" in caplog.text
