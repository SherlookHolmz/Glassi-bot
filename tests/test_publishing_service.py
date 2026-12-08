import asyncio
from types import SimpleNamespace

import pytest
from aiogram.enums import ChatMemberStatus, ChatType
from aiogram.exceptions import (
    TelegramBadRequest,
    TelegramForbiddenError,
    TelegramNetworkError,
    TelegramRetryAfter,
)
from sqlalchemy import select

from app.db.models import UserAccount
from app.db.models.message_draft import (
    DraftStatus,
    PublishBatch,
    PublishAttempt,
    PublishAttemptStatus,
    PublishBatchStatus,
)
from app.services.destinations import DestinationService
from app.services.publishing import PublishingService
from app.services.studio import MessageStudioService
from app.services.studio_validation import MediaItemSpec, ValidationError
from app.services.users import UserService


class FakeVerifyBot:
    id = 9001

    async def get_chat(self, chat_id):
        return SimpleNamespace(
            id=chat_id,
            type=ChatType.CHANNEL,
            title=f"Dest {chat_id}",
            username="dest_ch",
            is_forum=False,
        )

    async def get_chat_member(self, chat_id, user_id):
        return SimpleNamespace(status=ChatMemberStatus.ADMINISTRATOR, can_post_messages=True)


class FakePublishingBot:
    def __init__(self, *, bot_id=9001, chat_rules=None, send_side_effects=None):
        self.bot_id = bot_id
        self.chat_rules = dict(chat_rules or {})
        self.send_side_effects = dict(send_side_effects or {})
        self.sent_calls = []
        self.get_chat_member_user_ids = []
        self._msg_seq = 100

    async def get_me(self):
        return SimpleNamespace(id=self.bot_id, is_bot=True, username="glassi_test_bot")

    async def get_chat(self, chat_id):
        rule = self.chat_rules.get(chat_id, {})
        if "get_chat_exc" in rule:
            raise rule["get_chat_exc"]
        return SimpleNamespace(
            id=rule.get("actual_chat_id", chat_id),
            type=rule.get("chat_type", ChatType.CHANNEL),
            title=rule.get("title", f"Dest {chat_id}"),
            username=rule.get("username", "dest_ch"),
            is_forum=rule.get("is_forum", False),
        )

    async def get_chat_member(self, chat_id, user_id):
        self.get_chat_member_user_ids.append(user_id)
        assert user_id == self.bot_id
        rule = self.chat_rules.get(chat_id, {})
        return SimpleNamespace(
            status=rule.get("status", ChatMemberStatus.ADMINISTRATOR),
            can_post_messages=rule.get("can_post_messages", True),
            can_send_messages=rule.get("can_send_messages", True),
        )

    async def send_message(self, **kwargs):
        chat_id = kwargs["chat_id"]
        if chat_id in self.send_side_effects:
            effect = self.send_side_effects[chat_id]
            if callable(effect):
                return await effect(kwargs)
            raise effect
        self._msg_seq += 1
        self.sent_calls.append(("message", kwargs))
        return SimpleNamespace(message_id=self._msg_seq)

    async def send_media_group(self, **kwargs):
        self._msg_seq += 1
        id1 = self._msg_seq
        self._msg_seq += 1
        id2 = self._msg_seq
        self.sent_calls.append(("album", kwargs))
        return [SimpleNamespace(message_id=id1), SimpleNamespace(message_id=id2)]


async def _setup_actor_and_channel(database, chat_id=-1001, *, is_forum=False, thread_id=None):
    users = UserService(database.sessions, owner_telegram_id=101)
    owner = await users.ensure_owner()
    dest_service = DestinationService(database.sessions)

    class CustomVerify(FakeVerifyBot):
        async def get_chat(self, cid):
            return SimpleNamespace(
                id=cid,
                type=ChatType.SUPERGROUP if is_forum else ChatType.CHANNEL,
                title=f"Dest {cid}",
                username="dest_ch",
                is_forum=is_forum,
            )

    dest = await dest_service.add_chat(
        CustomVerify(),
        added_by_user_id=owner.id,
        chat_id=chat_id,
        message_thread_id=thread_id,
    )
    return users, owner, dest_service, dest


@pytest.mark.asyncio
async def test_preview_enforces_ownership_and_private_chat_only(database):
    users, owner, _dest_svc, _dest = await _setup_actor_and_channel(database)
    await users.add_admin(202, added_by_user_id=owner.id)
    admin = await users.get_identity(202)
    assert admin is not None

    studio = MessageStudioService(database.sessions)
    publishing = PublishingService(database.sessions)
    draft = await studio.create_draft(owner)
    await studio.set_text(owner, draft.id, "<b>فقط مالک</b>")

    bot = FakePublishingBot()
    with pytest.raises(ValidationError, match="پیدا نشد"):
        await publishing.preview_in_private_chat(
            bot, actor=admin, private_chat_id=202, draft_id=draft.id
        )
    with pytest.raises(ValidationError, match="خصوصی"):
        await publishing.preview_in_private_chat(
            bot, actor=owner, private_chat_id=-1001, draft_id=draft.id
        )

    ids = await publishing.preview_in_private_chat(
        bot, actor=owner, private_chat_id=101, draft_id=draft.id
    )
    assert len(ids) == 1
    assert bot.sent_calls[0][1]["chat_id"] == 101


@pytest.mark.asyncio
async def test_preview_translates_telegram_bad_request_to_controlled_validation_error(database):
    users = UserService(database.sessions, owner_telegram_id=101)
    owner = await users.ensure_owner()
    studio = MessageStudioService(database.sessions)
    publishing = PublishingService(database.sessions)
    draft = await studio.create_draft(owner)
    await studio.set_text(owner, draft.id, "متن پیش‌نمایش")

    bot = FakePublishingBot(
        send_side_effects={
            101: TelegramBadRequest(method="sendMessage", message="wrong file identifier")
        }
    )
    with pytest.raises(ValidationError, match="درخواست نامعتبر تلگرام"):
        await publishing.preview_in_private_chat(
            bot, actor=owner, private_chat_id=101, draft_id=draft.id
        )


@pytest.mark.asyncio
async def test_webapp_button_is_rejected_before_publish_batch_is_created(database):
    users, owner, _dest_svc, dest = await _setup_actor_and_channel(database)
    studio = MessageStudioService(database.sessions)
    publishing = PublishingService(database.sessions)
    draft = await studio.create_draft(owner)
    await studio.set_text(owner, draft.id, "متن با WebApp")
    await studio.set_buttons_from_text(
        owner, draft.id, "باز کردن | webapp | https://app.example.com"
    )

    bot = FakePublishingBot()
    with pytest.raises(ValidationError, match="WebApp فقط"):
        await publishing.publish_draft(
            bot,
            actor=owner,
            draft_id=draft.id,
            destination_ids=[dest.id],
            batch_key="webapp-channel-batch-0001",
        )

    async with database.sessions() as session:
        assert await session.scalar(select(PublishBatch.id)) is None
        assert await session.scalar(select(PublishAttempt.id)) is None
    assert bot.sent_calls == []


@pytest.mark.asyncio
async def test_deactivated_actor_cannot_preview_or_publish(database):
    users, owner, _dest_svc, dest = await _setup_actor_and_channel(database)
    await users.add_admin(202, added_by_user_id=owner.id)
    stale_admin = await users.get_identity(202)
    assert stale_admin is not None

    studio = MessageStudioService(database.sessions)
    publishing = PublishingService(database.sessions)
    admin_draft = await studio.create_draft(stale_admin)
    await studio.set_text(stale_admin, admin_draft.id, "<b>پیش‌نویس</b>")

    async with database.sessions.begin() as session:
        admin_row = await session.scalar(
            select(UserAccount).where(UserAccount.id == stale_admin.id)
        )
        assert admin_row is not None
        admin_row.is_active = False

    bot = FakePublishingBot()
    with pytest.raises(ValidationError, match="پیدا نشد"):
        await publishing.preview_in_private_chat(
            bot, actor=stale_admin, private_chat_id=202, draft_id=admin_draft.id
        )
    with pytest.raises(ValidationError, match="پیدا نشد"):
        await publishing.publish_draft(
            bot,
            actor=stale_admin,
            draft_id=admin_draft.id,
            destination_ids=[dest.id],
            batch_key="stale-admin-0001",
        )
    assert bot.sent_calls == []


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("rule", "expected_fragment"),
    [
        (
            {"get_chat_exc": TelegramForbiddenError(method="getChat", message="kicked")},
            "دسترسی ندارد",
        ),
        ({"status": ChatMemberStatus.MEMBER}, "Administrator"),
        ({"can_post_messages": False}, "can_post_messages"),
        (
            {"chat_type": ChatType.SUPERGROUP, "can_send_messages": False},
            "هم‌خوانی ندارد",
        ),
        (
            {"get_chat_exc": TelegramRetryAfter(method="getChat", message="flood", retry_after=5)},
            "Retry after 5s",
        ),
        (
            {"get_chat_exc": TelegramNetworkError(method="getChat", message="timeout")},
            "شبکه",
        ),
    ],
)
async def test_destination_revalidation_fails_closed_before_sending(
    database,
    rule,
    expected_fragment,
):
    _users, owner, _dest_svc, dest = await _setup_actor_and_channel(database, chat_id=-1001)
    studio = MessageStudioService(database.sessions)
    publishing = PublishingService(database.sessions)
    draft = await studio.create_draft(owner)
    await studio.set_text(owner, draft.id, "متن تست")

    bot = FakePublishingBot(chat_rules={-1001: rule})
    result = await publishing.publish_draft(
        bot,
        actor=owner,
        draft_id=draft.id,
        destination_ids=[dest.id],
        batch_key="batch-reval-0001",
    )
    assert result.status == PublishBatchStatus.FAILED
    assert result.attempts[0].status == PublishAttemptStatus.FAILED
    assert expected_fragment in (result.attempts[0].error or "")
    assert bot.sent_calls == []


@pytest.mark.asyncio
async def test_group_can_send_messages_false_and_invalid_forum_topic_rejected(database):
    _users, owner, dest_svc, forum_dest = await _setup_actor_and_channel(
        database, chat_id=-1005, is_forum=True, thread_id=42
    )

    class GroupVerifyBot(FakeVerifyBot):
        async def get_chat(self, cid):
            return SimpleNamespace(
                id=cid,
                type=ChatType.SUPERGROUP,
                title=f"Group {cid}",
                username=None,
                is_forum=False,
            )

    group_dest = await dest_svc.add_chat(
        GroupVerifyBot(),
        added_by_user_id=owner.id,
        chat_id=-1006,
    )
    studio = MessageStudioService(database.sessions)
    publishing = PublishingService(database.sessions)
    draft = await studio.create_draft(owner)
    await studio.set_text(owner, draft.id, "متن")

    bot = FakePublishingBot(
        chat_rules={
            -1005: {"chat_type": ChatType.SUPERGROUP, "is_forum": False},
            -1006: {"chat_type": ChatType.SUPERGROUP, "can_send_messages": False},
        }
    )
    result = await publishing.publish_draft(
        bot,
        actor=owner,
        draft_id=draft.id,
        destination_ids=[forum_dest.id, group_dest.id],
        batch_key="batch-forum-0001",
    )
    assert result.status == PublishBatchStatus.FAILED
    assert "Forum" in (result.attempts[0].error or "")
    assert "مجوز ارسال پیام" in (result.attempts[1].error or "")
    assert bot.sent_calls == []


@pytest.mark.asyncio
async def test_inactive_or_missing_destination_rejected(database):
    _users, owner, dest_svc, dest = await _setup_actor_and_channel(database, chat_id=-1001)
    await dest_svc.set_active(dest.id, active=False)
    studio = MessageStudioService(database.sessions)
    publishing = PublishingService(database.sessions)
    draft = await studio.create_draft(owner)
    await studio.set_text(owner, draft.id, "متن")

    bot = FakePublishingBot()
    with pytest.raises(ValidationError, match="غیرفعال"):
        await publishing.publish_draft(
            bot,
            actor=owner,
            draft_id=draft.id,
            destination_ids=[dest.id],
            batch_key="inactive-publish-0001",
        )
    with pytest.raises(ValidationError, match="پیدا نشد"):
        await publishing.publish_draft(
            bot,
            actor=owner,
            draft_id=draft.id,
            destination_ids=[9999],
            batch_key="missing-publish-0001",
        )


@pytest.mark.asyncio
async def test_batch_idempotency_concurrency_and_replay_after_dest_deactivation(database):
    _users, owner, dest_svc, dest = await _setup_actor_and_channel(database, chat_id=-1001)
    studio = MessageStudioService(database.sessions)
    publishing = PublishingService(database.sessions)
    draft = await studio.create_draft(owner)
    await studio.set_text(owner, draft.id, "پیام هم‌زمان")

    bot = FakePublishingBot()
    r1, r2 = await asyncio.gather(
        publishing.publish_draft(
            bot,
            actor=owner,
            draft_id=draft.id,
            destination_ids=[dest.id],
            batch_key="same-batch-key-0001",
        ),
        publishing.publish_draft(
            bot,
            actor=owner,
            draft_id=draft.id,
            destination_ids=[dest.id],
            batch_key="same-batch-key-0001",
        ),
    )
    assert len(bot.sent_calls) == 1
    assert {r1.replayed, r2.replayed} == {False, True}
    assert bot.get_chat_member_user_ids == [9001]

    # Even after the destination becomes inactive, replaying the completed batch_key
    # returns the persisted batch result safely without re-sending.
    await dest_svc.set_active(dest.id, active=False)
    r3 = await publishing.publish_draft(
        bot,
        actor=owner,
        draft_id=draft.id,
        destination_ids=[dest.id],
        batch_key="same-batch-key-0001",
    )
    assert r3.replayed is True
    assert r3.status == PublishBatchStatus.COMPLETED
    assert len(bot.sent_calls) == 1

    # Re-enable and run an intentional new batch_key.
    await dest_svc.set_active(dest.id, active=True, bot=FakeVerifyBot())
    r4 = await publishing.publish_draft(
        bot,
        actor=owner,
        draft_id=draft.id,
        destination_ids=[dest.id],
        batch_key="new-batch-key-0002",
    )
    assert r4.replayed is False and r4.batch_id != r1.batch_id
    assert len(bot.sent_calls) == 2


@pytest.mark.asyncio
async def test_partial_success_and_unknown_outcome_without_auto_retry(database):
    _users, owner, dest_svc, d1 = await _setup_actor_and_channel(database, chat_id=-1001)
    d2 = await dest_svc.add_chat(FakeVerifyBot(), added_by_user_id=owner.id, chat_id=-1002)
    d3 = await dest_svc.add_chat(FakeVerifyBot(), added_by_user_id=owner.id, chat_id=-1003)

    studio = MessageStudioService(database.sessions)
    publishing = PublishingService(database.sessions)
    draft = await studio.create_draft(owner)
    await studio.set_text(owner, draft.id, "ارسال چندمقصدی")

    bot = FakePublishingBot(
        send_side_effects={
            -1002: TelegramForbiddenError(method="sendMessage", message="Blocked"),
            -1003: TelegramNetworkError(method="sendMessage", message="Socket reset"),
        }
    )
    result = await publishing.publish_draft(
        bot,
        actor=owner,
        draft_id=draft.id,
        destination_ids=[d1.id, d2.id, d3.id],
        batch_key="multi-unknown-0001",
    )
    assert result.status == PublishBatchStatus.REQUIRES_ATTENTION
    assert result.attempts[0].status == PublishAttemptStatus.SENT
    assert result.attempts[1].status == PublishAttemptStatus.FAILED
    assert result.attempts[2].status == PublishAttemptStatus.UNKNOWN

    replayed = await publishing.publish_draft(
        bot,
        actor=owner,
        draft_id=draft.id,
        destination_ids=[d1.id, d2.id, d3.id],
        batch_key="multi-unknown-0001",
    )
    assert replayed.replayed is True
    assert len(bot.sent_calls) == 1

    saved_draft = await studio.get_draft(owner, draft.id)
    assert saved_draft is not None and saved_draft.status == DraftStatus.PUBLISHED


@pytest.mark.asyncio
async def test_album_persists_all_returned_message_ids(database):
    _users, owner, _dest_svc, dest = await _setup_actor_and_channel(database, chat_id=-1009)
    studio = MessageStudioService(database.sessions)
    publishing = PublishingService(database.sessions)
    draft = await studio.create_draft(owner)
    await studio.set_text(owner, draft.id, "آلبوم تست")
    await studio.add_media_item(owner, draft.id, MediaItemSpec("photo", "p1"))
    await studio.add_media_item(owner, draft.id, MediaItemSpec("photo", "p2"))

    bot = FakePublishingBot()
    result = await publishing.publish_draft(
        bot,
        actor=owner,
        draft_id=draft.id,
        destination_ids=[dest.id],
        batch_key="album-batch-0001",
    )
    assert result.status == PublishBatchStatus.COMPLETED
    assert len(result.attempts[0].telegram_message_ids) == 2

    async with database.sessions() as session:
        attempt = await session.scalar(
            select(PublishAttempt).where(PublishAttempt.batch_id == result.batch_id)
        )
        assert attempt is not None
        assert len(attempt.telegram_message_ids_json) == 2
