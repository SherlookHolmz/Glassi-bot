import pytest

from app.bot.dispatcher import build_dispatcher
from app.bot.handlers import start
from app.bot.handlers.errors import unhandled_update_error
from app.bot.storage import SQLAlchemyFSMStorage
from app.db.models import UserRole
from app.services.users import UserService


@pytest.mark.asyncio
async def test_start_handler_sends_personalized_persian_welcome_message(database):
    users = UserService(database.sessions, owner_telegram_id=101)
    actor = await users.ensure_owner()
    dispatcher = build_dispatcher(
        SQLAlchemyFSMStorage(database.sessions),
        database.sessions,
        owner_telegram_id=101,
    )

    class FakeMessage:
        response = None
        markup = None

        async def answer(self, text, **kwargs):
            self.response = text
            self.markup = kwargs.get("reply_markup")

    message = FakeMessage()
    try:
        handler = next(
            item.callback
            for item in start.router.message.handlers
            if item.callback.__name__ == "start_handler"
        )
        await handler(message, actor)
        assert message.response is not None
        assert "Glassi Bot" in message.response
        assert actor.role == UserRole.OWNER
        assert message.markup is not None
        registered_error_handlers = [item.callback for item in dispatcher.errors.handlers]
        assert unhandled_update_error in registered_error_handlers
    finally:
        await dispatcher.fsm.close()
