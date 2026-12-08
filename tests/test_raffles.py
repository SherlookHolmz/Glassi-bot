from datetime import UTC, datetime, timedelta

import pytest

from sqlalchemy import update

from app.db.models import Raffle
from app.services.raffles import RaffleError, RaffleService, WINNING_SLOT_VALUES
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


@pytest.mark.asyncio
async def test_raffle_announces_jackpot_winner_after_deadline(database):
    owner = await UserService(database.sessions, owner_telegram_id=101).ensure_owner()
    service = RaffleService(database.sessions)
    raffle_id = await service.create(
        created_by_user_id=owner.id,
        channel_id=-100123456789,
        channel_title="Test channel",
        channel_username="test_channel",
        prize="Premium gift",
        closes_at=datetime.now(UTC) + timedelta(hours=1),
    )
    await service.claim_entry(
        raffle_id,
        telegram_user_id=303,
        display_name="Winner <User>",
        username="winner",
    )
    await service.complete_entry(raffle_id, 303, dice_value=64)

    async with database.sessions.begin() as session:
        await session.execute(
            update(Raffle)
            .where(Raffle.id == raffle_id)
            .values(closes_at=datetime.now(UTC) - timedelta(seconds=1))
        )

    class FakeBot:
        sent = []

        async def send_message(self, chat_id, text, **kwargs):
            self.sent.append((chat_id, text, kwargs))

    bot = FakeBot()
    assert await service.process_due(bot) == 1
    assert len(bot.sent) == 1
    assert "Winner &lt;User&gt;" in bot.sent[0][1]
    assert "303" in bot.sent[0][1]
    async with database.sessions() as session:
        raffle = await session.get(Raffle, raffle_id)
        assert raffle.status == "completed"
        assert raffle.winner_user_id == 303


def test_slot_machine_matching_reel_values_are_winning():
    assert set(WINNING_SLOT_VALUES) == {1, 22, 43, 64}



@pytest.mark.asyncio
async def test_raffle_validation_and_failed_state(database):
    owner = await UserService(database.sessions, owner_telegram_id=101).ensure_owner()
    service = RaffleService(database.sessions)
    with pytest.raises(RaffleError):
        await service.create(
            created_by_user_id=owner.id,
            channel_id=-100123456789,
            channel_title="Channel",
            channel_username=None,
            prize=" ",
            closes_at=datetime.now(UTC) + timedelta(hours=1),
        )
    with pytest.raises(RaffleError):
        await service.create(
            created_by_user_id=owner.id,
            channel_id=-100123456789,
            channel_title="Channel",
            channel_username=None,
            prize="Prize",
            closes_at=datetime.now(UTC).replace(tzinfo=None) + timedelta(hours=1),
        )

    raffle_id = await service.create(
        created_by_user_id=owner.id,
        channel_id=-100123456789,
        channel_title="Channel",
        channel_username=None,
        prize="Prize",
        closes_at=datetime.now(UTC) + timedelta(hours=1),
    )
    await service.mark_failed(raffle_id)
    async with database.sessions() as session:
        raffle = await session.get(Raffle, raffle_id)
        assert raffle.status == "failed"


@pytest.mark.asyncio
async def test_raffle_closes_without_winner_and_announces_no_jackpot(database):
    owner = await UserService(database.sessions, owner_telegram_id=101).ensure_owner()
    service = RaffleService(database.sessions)
    raffle_id = await service.create(
        created_by_user_id=owner.id,
        channel_id=-100123456789,
        channel_title="Channel",
        channel_username=None,
        prize="Prize",
        closes_at=datetime.now(UTC) + timedelta(hours=1),
    )
    async with database.sessions.begin() as session:
        await session.execute(
            update(Raffle)
            .where(Raffle.id == raffle_id)
            .values(closes_at=datetime.now(UTC) - timedelta(seconds=1))
        )

    class FakeBot:
        sent = []

        async def send_message(self, chat_id, text, **kwargs):
            self.sent.append((chat_id, text, kwargs))

    bot = FakeBot()
    assert await service.process_due(bot) == 1
    assert "برنده‌ای اعلام نشد" in bot.sent[0][1]
    async with database.sessions() as session:
        raffle = await session.get(Raffle, raffle_id)
        assert raffle.status == "completed"
        assert raffle.winner_user_id is None
