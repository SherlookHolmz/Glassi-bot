from datetime import UTC, datetime, timedelta

import pytest

from app.services.raffles import RaffleService
from app.services.users import UserService


@pytest.mark.asyncio
async def test_raffle_allows_one_roll_per_user(database):
    owner = await UserService(database.sessions, owner_telegram_id=101).ensure_owner()
    service = RaffleService(database.sessions)
    raffle_id = await service.create(
        created_by_user_id=owner.id,
        channel_id=-100123456789,
        channel_title="Test channel",
        channel_username="test_channel",
        prize="Gift card",
        closes_at=datetime.now(UTC) + timedelta(hours=1),
    )

    first = await service.claim_entry(
        raffle_id,
        telegram_user_id=202,
        display_name="Participant",
        username="participant",
    )
    duplicate = await service.claim_entry(
        raffle_id,
        telegram_user_id=202,
        display_name="Participant",
        username="participant",
    )
    assert first is True
    assert duplicate is False

    await service.complete_entry(raffle_id, 202, dice_value=None)
    retry = await service.claim_entry(
        raffle_id,
        telegram_user_id=202,
        display_name="Participant",
        username="participant",
    )
    assert retry is True
    await service.complete_entry(raffle_id, 202, dice_value=64)
    duplicate_after_success = await service.claim_entry(
        raffle_id,
        telegram_user_id=202,
        display_name="Participant",
        username="participant",
    )
    assert duplicate_after_success is False


@pytest.mark.asyncio
async def test_raffle_rejects_closed_or_unknown_raffle(database):
    service = RaffleService(database.sessions)
    accepted = await service.claim_entry(
        999999,
        telegram_user_id=202,
        display_name="Participant",
        username=None,
    )
    assert accepted is False
