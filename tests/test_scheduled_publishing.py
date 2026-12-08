from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest
from sqlalchemy import update
from aiogram.enums import ChatMemberStatus, ChatType

from app.services.destinations import DestinationService
from app.db.models import PublishBatchStatus, ScheduledPublish
from app.services.publishing import PublishingService
from app.services.scheduled_publishing import ScheduledPublishService
from app.services.studio import MessageStudioService
from app.services.studio_validation import ValidationError
from app.services.users import UserService


class FakeBot:
    id = 9001

    async def get_chat(self, chat_id):
        return SimpleNamespace(
            id=chat_id,
            type=ChatType.CHANNEL,
            title="Scheduled channel",
            username="scheduled_channel",
            is_forum=False,
        )

    async def get_chat_member(self, chat_id, user_id):
        return SimpleNamespace(
            status=ChatMemberStatus.ADMINISTRATOR,
            can_post_messages=True,
        )


@pytest.mark.asyncio
async def test_schedule_persists_future_publish(database):
    owner = await UserService(database.sessions, owner_telegram_id=101).ensure_owner()
    studio = MessageStudioService(database.sessions)
    destinations = DestinationService(database.sessions)
    publishing = PublishingService(database.sessions)
    scheduler = ScheduledPublishService(database.sessions, publishing)

    draft = await studio.create_draft(owner, title="Scheduled")
    await studio.set_text(owner, draft.id, "This will be published later.")
    destination = await destinations.add_chat(
        FakeBot(),
        added_by_user_id=owner.id,
        chat_id=-100123456789,
    )
    run_at = datetime.now(UTC) + timedelta(days=31)

    scheduled = await scheduler.schedule(
        owner,
        draft_id=draft.id,
        destination_ids=[destination.id],
        run_at=run_at,
    )

    assert scheduled.id > 0
    assert scheduled.draft_id == draft.id
    assert scheduled.destination_count == 1
    assert scheduled.status == "pending"


@pytest.mark.asyncio
async def test_schedule_rejects_past_time_and_inactive_destination(database):
    owner = await UserService(database.sessions, owner_telegram_id=101).ensure_owner()
    studio = MessageStudioService(database.sessions)
    destinations = DestinationService(database.sessions)
    publishing = PublishingService(database.sessions)
    scheduler = ScheduledPublishService(database.sessions, publishing)

    draft = await studio.create_draft(owner, title="Invalid schedule")
    await studio.set_text(owner, draft.id, "Content")
    destination = await destinations.add_chat(
        FakeBot(),
        added_by_user_id=owner.id,
        chat_id=-100123456789,
    )

    with pytest.raises(ValidationError):
        await scheduler.schedule(
            owner,
            draft_id=draft.id,
            destination_ids=[destination.id],
            run_at=datetime.now(UTC) - timedelta(seconds=1),
        )

    await destinations.set_active(destination.id, active=False)
    with pytest.raises(ValidationError):
        await scheduler.schedule(
            owner,
            draft_id=draft.id,
            destination_ids=[destination.id],
            run_at=datetime.now(UTC) + timedelta(hours=1),
        )


@pytest.mark.asyncio
async def test_due_schedule_publishes_once_and_marks_completed(database):
    owner = await UserService(database.sessions, owner_telegram_id=101).ensure_owner()
    studio = MessageStudioService(database.sessions)
    destinations = DestinationService(database.sessions)
    publishing = PublishingService(database.sessions)
    calls = []

    async def fake_publish_draft(
        bot,
        *,
        actor,
        draft_id,
        destination_ids,
        batch_key,
    ):
        calls.append((actor.id, draft_id, destination_ids, batch_key))
        return SimpleNamespace(status=PublishBatchStatus.COMPLETED)

    publishing.publish_draft = fake_publish_draft
    scheduler = ScheduledPublishService(database.sessions, publishing)
    draft = await studio.create_draft(owner, title="Due")
    await studio.set_text(owner, draft.id, "Scheduled content")
    destination = await destinations.add_chat(
        FakeBot(),
        added_by_user_id=owner.id,
        chat_id=-100123456789,
    )
    scheduled = await scheduler.schedule(
        owner,
        draft_id=draft.id,
        destination_ids=[destination.id],
        run_at=datetime.now(UTC) + timedelta(days=1),
    )
    async with database.sessions.begin() as session:
        await session.execute(
            update(ScheduledPublish)
            .where(ScheduledPublish.id == scheduled.id)
            .values(run_at=datetime.now(UTC) - timedelta(seconds=1))
        )

    assert await scheduler.process_due(object()) == 1
    assert len(calls) == 1
    assert calls[0][0:3] == (owner.id, draft.id, [destination.id])
    async with database.sessions() as session:
        row = await session.get(ScheduledPublish, scheduled.id)
        assert row.status == "completed"
        assert row.batch_key == calls[0][3]


@pytest.mark.asyncio
async def test_interrupted_scheduled_job_returns_to_pending(database):
    owner = await UserService(database.sessions, owner_telegram_id=101).ensure_owner()
    studio = MessageStudioService(database.sessions)
    destinations = DestinationService(database.sessions)
    publishing = PublishingService(database.sessions)
    scheduler = ScheduledPublishService(database.sessions, publishing)
    draft = await studio.create_draft(owner, title="Interrupted")
    await studio.set_text(owner, draft.id, "Content")
    destination = await destinations.add_chat(
        FakeBot(),
        added_by_user_id=owner.id,
        chat_id=-100123456789,
    )
    scheduled = await scheduler.schedule(
        owner,
        draft_id=draft.id,
        destination_ids=[destination.id],
        run_at=datetime.now(UTC) + timedelta(hours=1),
    )
    async with database.sessions.begin() as session:
        await session.execute(
            update(ScheduledPublish)
            .where(ScheduledPublish.id == scheduled.id)
            .values(status="sending")
        )

    assert await scheduler.recover_interrupted() == 1
    async with database.sessions() as session:
        row = await session.get(ScheduledPublish, scheduled.id)
        assert row.status == "pending"



@pytest.mark.asyncio
async def test_due_schedule_records_publish_failure(database):
    owner = await UserService(database.sessions, owner_telegram_id=101).ensure_owner()
    studio = MessageStudioService(database.sessions)
    destinations = DestinationService(database.sessions)
    publishing = PublishingService(database.sessions)

    async def fail_publish(*_args, **_kwargs):
        raise RuntimeError("simulated publish failure")

    publishing.publish_draft = fail_publish
    scheduler = ScheduledPublishService(database.sessions, publishing)
    draft = await studio.create_draft(owner, title="Failure")
    await studio.set_text(owner, draft.id, "Content")
    destination = await destinations.add_chat(
        FakeBot(),
        added_by_user_id=owner.id,
        chat_id=-100123456789,
    )
    scheduled = await scheduler.schedule(
        owner,
        draft_id=draft.id,
        destination_ids=[destination.id],
        run_at=datetime.now(UTC) + timedelta(hours=1),
    )
    async with database.sessions.begin() as session:
        await session.execute(
            update(ScheduledPublish)
            .where(ScheduledPublish.id == scheduled.id)
            .values(run_at=datetime.now(UTC) - timedelta(seconds=1))
        )

    assert await scheduler.process_due(object()) == 1
    async with database.sessions() as session:
        row = await session.get(ScheduledPublish, scheduled.id)
        assert row.status == "failed"
        assert "simulated publish failure" in row.error_message
