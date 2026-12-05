import pytest

from app.bot.dispatcher import build_dispatcher
from app.bot.storage import SQLAlchemyFSMStorage


@pytest.mark.asyncio
async def test_start_handler_sends_persian_welcome_message(database):
    dispatcher = build_dispatcher(SQLAlchemyFSMStorage(database.sessions))

    class FakeMessage:
        response = None

        async def answer(self, text):
            self.response = text

    message = FakeMessage()
    try:
        handler = dispatcher.message.handlers[0]
        await handler.callback(message)
        assert message.response is not None
        assert "Glassi Bot" in message.response
        assert "پیام‌ساز" in message.response
    finally:
        await dispatcher.fsm.close()
