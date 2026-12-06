from types import SimpleNamespace

import pytest
from aiogram.enums import ChatMemberStatus, ChatType
from sqlalchemy.exc import IntegrityError

from app.services.destinations import DestinationError, DestinationService
from app.services.users import UserService


class FakeBot:
    id = 9001

    def __init__(
        self,
        *,
        chat_type=ChatType.CHANNEL,
        status=ChatMemberStatus.ADMINISTRATOR,
        can_post_messages=True,
        is_forum=False,
        title="Test destination",
    ):
        self.chat_type = chat_type
        self.status = status
        self.can_post_messages = can_post_messages
        self.is_forum = is_forum
        self.title = title
        self.chat_calls = 0
        self.member_calls = 0

    async def get_chat(self, chat_id):
        self.chat_calls += 1
        return SimpleNamespace(
            id=chat_id,
            type=self.chat_type,
            title=self.title,
            username="test_destination",
            is_forum=self.is_forum,
        )

    async def get_chat_member(self, chat_id, user_id):
        self.member_calls += 1
        assert user_id == self.id
        return SimpleNamespace(status=self.status, can_post_messages=self.can_post_messages)


@pytest.fixture
async def destination_context(database):
    owner = await UserService(database.sessions, owner_telegram_id=101).ensure_owner()
    return DestinationService(database.sessions), owner


@pytest.mark.asyncio
async def test_channel_requires_bot_admin_and_post_permission(destination_context):
    service, owner = destination_context
    bot = FakeBot(can_post_messages=False)
    with pytest.raises(DestinationError, match="مجوز ارسال"):
        await service.add_chat(bot, added_by_user_id=owner.id, chat_id=-100123456)
    assert bot.chat_calls == 1 and bot.member_calls == 1
    assert await service.list_destinations() == []


@pytest.mark.asyncio
async def test_member_without_admin_rights_cannot_register_destination(destination_context):
    service, owner = destination_context
    bot = FakeBot(status=ChatMemberStatus.MEMBER)
    with pytest.raises(DestinationError, match="Administrator"):
        await service.add_chat(bot, added_by_user_id=owner.id, chat_id=-100123456)
    assert await service.list_destinations() == []


@pytest.mark.asyncio
async def test_successful_channel_registration_is_idempotent(destination_context):
    service, owner = destination_context
    bot = FakeBot(title="خبرهای آزمایشی")
    first = await service.add_chat(bot, added_by_user_id=owner.id, chat_id=-100123456)
    second = await service.add_chat(bot, added_by_user_id=owner.id, chat_id=-100123456)
    assert first.id == second.id
    assert second.chat_type == ChatType.CHANNEL.value
    assert second.title == "خبرهای آزمایشی"
    assert second.is_active is True
    assert len(await service.list_destinations()) == 1


@pytest.mark.asyncio
async def test_group_registration_does_not_require_channel_post_flag(destination_context):
    service, owner = destination_context
    bot = FakeBot(chat_type=ChatType.SUPERGROUP, can_post_messages=False, title="گروه آزمایشی")
    item = await service.add_chat(bot, added_by_user_id=owner.id, chat_id=-100987654)
    assert item.chat_type == ChatType.SUPERGROUP.value
    assert item.is_active is True


@pytest.mark.asyncio
async def test_forum_topic_is_distinct_and_requires_forum(destination_context):
    service, owner = destination_context
    bot = FakeBot(chat_type=ChatType.SUPERGROUP, can_post_messages=False, is_forum=True)
    topic = await service.add_chat(
        bot, added_by_user_id=owner.id, chat_id=-100987654, message_thread_id=55
    )
    assert topic.message_thread_id == 55
    assert len(await service.list_destinations()) == 1
    with pytest.raises(DestinationError, match="Forum"):
        await service.add_chat(
            FakeBot(chat_type=ChatType.SUPERGROUP, is_forum=False),
            added_by_user_id=owner.id,
            chat_id=-100987654,
            message_thread_id=56,
        )


@pytest.mark.asyncio
async def test_bot_membership_removal_deactivates_all_chat_topics(destination_context):
    service, owner = destination_context
    bot = FakeBot(chat_type=ChatType.SUPERGROUP, is_forum=True)
    await service.add_chat(bot, added_by_user_id=owner.id, chat_id=-100987654)
    await service.add_chat(bot, added_by_user_id=owner.id, chat_id=-100987654, message_thread_id=55)
    affected = await service.sync_bot_membership(
        chat_id=-100987654,
        chat_type=ChatType.SUPERGROUP.value,
        member_status=ChatMemberStatus.LEFT.value,
        can_post_messages=None,
    )
    assert affected == 2
    assert all(not item.is_active for item in await service.list_destinations())


@pytest.mark.asyncio
async def test_invalid_database_owner_reference_is_rejected(database):
    service = DestinationService(database.sessions)
    with pytest.raises(IntegrityError):
        await service.add_chat(FakeBot(), added_by_user_id=999999, chat_id=-100123456)



@pytest.mark.asyncio
async def test_reactivation_rechecks_bot_admin_and_channel_post_permissions(destination_context):
    service, owner = destination_context
    original_bot = FakeBot(title="Verified channel")
    item = await service.add_chat(
        original_bot,
        added_by_user_id=owner.id,
        chat_id=-100112233,
    )
    await service.set_active(item.id, active=False)

    with pytest.raises(DestinationError, match="Administrator"):
        await service.set_active(
            item.id,
            active=True,
            bot=FakeBot(status=ChatMemberStatus.MEMBER),
        )
    assert (await service.list_destinations())[0].is_active is False

    with pytest.raises(DestinationError, match="مجوز ارسال"):
        await service.set_active(
            item.id,
            active=True,
            bot=FakeBot(can_post_messages=False),
        )

    enabled = await service.set_active(item.id, active=True, bot=original_bot)
    assert enabled is not None and enabled.is_active is True
    assert enabled.title == "Verified channel"


@pytest.mark.asyncio
async def test_reactivation_without_bot_instance_fails_closed(destination_context):
    service, owner = destination_context
    item = await service.add_chat(
        FakeBot(),
        added_by_user_id=owner.id,
        chat_id=-100112234,
    )
    await service.set_active(item.id, active=False)
    with pytest.raises(DestinationError, match="بررسی دسترسی ربات"):
        await service.set_active(item.id, active=True)
