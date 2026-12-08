from __future__ import annotations

import pytest
from sqlalchemy import select

from app.db.models import Destination, MessageDraft
from app.db.models.message_draft import (
    PublishAttempt,
    DraftStatus,
    PublishAttemptStatus,
    PublishBatch,
    PublishBatchStatus,
)
from app.services.publishing import PublishingService
from app.services.studio import MessageStudioService
from app.services.users import UserService


@pytest.mark.asyncio
async def test_recover_interrupted_sends_marks_sending_unknown_and_pending_failed(database):
    owner = await UserService(database.sessions, owner_telegram_id=101).ensure_owner()
    draft = await MessageStudioService(database.sessions).create_draft(owner)

    async with database.sessions.begin() as session:
        destinations = [
            Destination(
                destination_key=f"-100{idx}:0",
                chat_id=-100_000 - idx,
                message_thread_id=None,
                chat_type="channel",
                title=f"Destination {idx}",
                username=None,
                is_forum=False,
                is_active=True,
                added_by_user_id=owner.id,
            )
            for idx in (1, 2)
        ]
        session.add_all(destinations)
        await session.flush()

        batch = PublishBatch(
            batch_key="recovery-test-batch-0001",
            draft_id=draft.id,
            created_by_user_id=owner.id,
            status=PublishBatchStatus.RUNNING.value,
        )
        session.add(batch)
        await session.flush()
        session.add_all(
            [
                PublishAttempt(
                    batch_id=batch.id,
                    destination_id=destinations[0].id,
                    status=PublishAttemptStatus.SENDING.value,
                    telegram_message_ids_json=[],
                ),
                PublishAttempt(
                    batch_id=batch.id,
                    destination_id=destinations[1].id,
                    status=PublishAttemptStatus.PENDING.value,
                    telegram_message_ids_json=[],
                ),
            ]
        )
        batch_id = batch.id

    service = PublishingService(database.sessions)
    assert await service.recover_interrupted_sends() == 1

    async with database.sessions() as session:
        batch = await session.get(PublishBatch, batch_id)
        attempts = list(
            (
                await session.scalars(
                    select(PublishAttempt)
                    .where(PublishAttempt.batch_id == batch_id)
                    .order_by(PublishAttempt.id)
                )
            ).all()
        )
        assert batch is not None
        assert batch.status == PublishBatchStatus.REQUIRES_ATTENTION.value
        assert [item.status for item in attempts] == [
            PublishAttemptStatus.UNKNOWN.value,
            PublishAttemptStatus.FAILED.value,
        ]

    # A second recovery pass is harmless and cannot re-send anything.
    assert await service.recover_interrupted_sends() == 0


@pytest.mark.asyncio
async def test_recovery_preserves_archived_draft_status(database):
    owner = await UserService(database.sessions, owner_telegram_id=101).ensure_owner()
    draft = await MessageStudioService(database.sessions).create_draft(owner)

    async with database.sessions.begin() as session:
        draft_row = await session.get(MessageDraft, draft.id)
        assert draft_row is not None
        draft_row.status = DraftStatus.ARCHIVED.value

        destination = Destination(
            destination_key="-199999:0",
            chat_id=-199999,
            message_thread_id=None,
            chat_type="channel",
            title="Archived recovery destination",
            username=None,
            is_forum=False,
            is_active=True,
            added_by_user_id=owner.id,
        )
        session.add(destination)
        await session.flush()

        batch = PublishBatch(
            batch_key="recovery-archived-draft-0001",
            draft_id=draft.id,
            created_by_user_id=owner.id,
            status=PublishBatchStatus.RUNNING.value,
        )
        session.add(batch)
        await session.flush()
        session.add(
            PublishAttempt(
                batch_id=batch.id,
                destination_id=destination.id,
                status=PublishAttemptStatus.SENT.value,
                telegram_message_id=777,
                telegram_message_ids_json=[777],
            )
        )

    service = PublishingService(database.sessions)
    assert await service.recover_interrupted_sends() == 1

    async with database.sessions() as session:
        saved_draft = await session.get(MessageDraft, draft.id)
        assert saved_draft is not None
        assert saved_draft.status == DraftStatus.ARCHIVED.value
