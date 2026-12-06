import pytest
from aiogram.enums import ChatType
from aiogram.types import Chat, Message, User

from app.bot.middlewares.authorization import AuthorizationMiddleware
from app.services.users import UserService


def private_message(user_id: int) -> Message:
    return Message.model_construct(
        message_id=1,
        date=None,
        chat=Chat(id=user_id, type=ChatType.PRIVATE),
        from_user=User(id=user_id, is_bot=False, first_name="Test user", username="tester"),
    )


@pytest.mark.asyncio
async def test_middleware_passes_active_owner_to_handler(database):
    owner = await UserService(database.sessions, owner_telegram_id=101).ensure_owner()
    middleware = AuthorizationMiddleware(database.sessions)
    event = private_message(101)
    called = {}

    async def handler(_event, data):
        called["actor"] = data["actor"]
        return "accepted"

    result = await middleware(handler, event, {})
    assert result == "accepted"
    assert called["actor"].id == owner.id


@pytest.mark.asyncio
async def test_middleware_blocks_unknown_user(database):
    middleware = AuthorizationMiddleware(database.sessions)
    event = private_message(202)
    sent = []

    async def answer(text):
        sent.append(text)

    event.answer = answer

    async def handler(*_args, **_kwargs):
        pytest.fail("Unauthorized user must not reach a handler")

    result = await middleware(handler, event, {})
    assert result is None and sent
    assert "فعال نشده" in sent[0]


@pytest.mark.asyncio
async def test_middleware_blocks_non_private_message(database):
    middleware = AuthorizationMiddleware(database.sessions)
    await UserService(database.sessions, owner_telegram_id=101).ensure_owner()
    event = private_message(101)
    event.chat = Chat(id=-100123, type=ChatType.SUPERGROUP)
    sent = []

    async def answer(text):
        sent.append(text)

    event.answer = answer

    async def handler(*_args, **_kwargs):
        pytest.fail("Group messages must not enter private management handlers")

    result = await middleware(handler, event, {})
    assert result is None and sent
    assert "گفت‌وگوی خصوصی" in sent[0]
