from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest
from aiogram.enums import ChatMemberStatus, ChatType

from app.services.destinations import DestinationService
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
