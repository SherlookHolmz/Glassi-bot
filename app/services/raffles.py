from __future__ import annotations

from datetime import UTC, datetime
from html import escape
import logging
import secrets
from typing import Any

from aiogram.exceptions import TelegramAPIError
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.db.models import Raffle, RaffleEntry

logger = logging.getLogger(__name__)
WINNING_SLOT_VALUES = (1, 22, 43, 64)


class RaffleError(ValueError):
    pass


class RaffleService:
    def __init__(self, sessions: async_sessionmaker) -> None:
        self._sessions = sessions

    async def create(
        self,
        *,
        created_by_user_id: int,
        channel_id: int,
        channel_title: str,
        channel_username: str | None,
        prize: str,
        closes_at: datetime,
    ) -> int:
        clean_prize = prize.strip()
        if not clean_prize or len(clean_prize) > 500:
            raise RaffleError("عنوان جایزه باید بین ۱ تا ۵۰۰ کاراکتر باشد.")
        if closes_at.tzinfo is None or closes_at <= datetime.now(UTC):
            raise RaffleError("زمان پایان قرعه‌کشی معتبر نیست.")
        async with self._sessions.begin() as session:
            row = Raffle(
                created_by_user_id=created_by_user_id,
                channel_id=channel_id,
                channel_title=channel_title[:255],
                channel_username=channel_username[:64] if channel_username else None,
                prize=clean_prize,
                closes_at=closes_at.astimezone(UTC),
                status="open",
            )
            session.add(row)
            await session.flush()
            return row.id

    async def set_post_message(self, raffle_id: int, message_id: int) -> None:
        async with self._sessions.begin() as session:
            row = await session.get(Raffle, raffle_id)
            if row is None:
                raise RaffleError("قرعه‌کشی پیدا نشد.")
            row.post_message_id = message_id

    async def mark_failed(self, raffle_id: int) -> None:
        async with self._sessions.begin() as session:
            row = await session.get(Raffle, raffle_id)
            if row is not None and row.status == "open":
                row.status = "failed"

    async def claim_entry(
        self,
        raffle_id: int,
        *,
        telegram_user_id: int,
        display_name: str,
        username: str | None,
    ) -> bool:
        now = datetime.now(UTC)
        try:
            async with self._sessions.begin() as session:
                raffle = await session.scalar(
                    select(Raffle).where(
                        Raffle.id == raffle_id,
                        Raffle.status == "open",
                        Raffle.closes_at > now,
                    )
                )
                if raffle is None:
                    return False
                existing = await session.scalar(
                    select(RaffleEntry).where(
                        RaffleEntry.raffle_id == raffle_id,
                        RaffleEntry.telegram_user_id == telegram_user_id,
                    )
                )
                if existing is not None:
                    if existing.status != "failed":
                        return False
                    existing.status = "rolling"
                    existing.dice_value = None
                    existing.display_name = display_name[:256]
                    existing.username = username[:64] if username else None
                else:
                    session.add(
                        RaffleEntry(
                            raffle_id=raffle_id,
                            telegram_user_id=telegram_user_id,
                            display_name=display_name[:256],
                            username=username[:64] if username else None,
                            status="rolling",
                        )
                    )
                await session.flush()
            return True
        except IntegrityError:
            return False

    async def complete_entry(
        self,
        raffle_id: int,
        telegram_user_id: int,
        *,
        dice_value: int | None,
    ) -> None:
        async with self._sessions.begin() as session:
            entry = await session.scalar(
                select(RaffleEntry).where(
                    RaffleEntry.raffle_id == raffle_id,
                    RaffleEntry.telegram_user_id == telegram_user_id,
                    RaffleEntry.status == "rolling",
                )
            )
            if entry is not None:
                entry.dice_value = dice_value
                entry.status = "completed" if dice_value is not None else "failed"

    async def process_due(self, bot: Any, *, limit: int = 10) -> int:
        closed = 0
        for _ in range(limit):
            async with self._sessions.begin() as session:
                now = datetime.now(UTC)
                raffle = await session.scalar(
                    select(Raffle)
                    .where(Raffle.status.in_({"open", "closing"}), Raffle.closes_at <= now)
                    .order_by(Raffle.closes_at, Raffle.id)
                    .limit(1)
                )
                if raffle is None:
                    break
                claim = await session.execute(
                    update(Raffle)
                    .where(Raffle.id == raffle.id, Raffle.status.in_({"open", "closing"}))
                    .values(status="closing")
                )
                if claim.rowcount != 1:
                    continue
                raffle_id = raffle.id
                channel_id = raffle.channel_id
                prize = raffle.prize

            async with self._sessions.begin() as session:
                raffle = await session.get(Raffle, raffle_id)
                entries = list(
                    (
                        await session.scalars(
                            select(RaffleEntry).where(
                                RaffleEntry.raffle_id == raffle_id,
                                RaffleEntry.status == "completed",
                                RaffleEntry.dice_value.in_(WINNING_SLOT_VALUES),
                            )
                        )
                    ).all()
                )
                winner = None
                if raffle is not None and raffle.winner_user_id is not None:
                    winner = next(
                        (
                            entry
                            for entry in entries
                            if entry.telegram_user_id == raffle.winner_user_id
                        ),
                        None,
                    )
                if winner is None and entries:
                    winner = secrets.choice(entries)
                winner_user_id = winner.telegram_user_id if winner is not None else None
                winner_display_name = winner.display_name if winner is not None else None
                if raffle is not None and raffle.winner_user_id is None:
                    raffle.winner_user_id = winner_user_id
                    raffle.winner_display_name = winner_display_name
                participant_count = len(
                    (
                        await session.scalars(
                            select(RaffleEntry.id).where(RaffleEntry.raffle_id == raffle_id)
                        )
                    ).all()
                )

            if winner is None:
                announcement = (
                    f"🎁 <b>قرعه‌کشی پایان یافت</b>\n"
                    f"جایزه: {escape(prize)}\n"
                    f"شرکت‌کنندگان: {participant_count}\n\n"
                    "این بار کسی به جک‌پات نرسید؛ برنده‌ای اعلام نشد."
                )
            else:
                announcement = (
                    f"🎉 <b>برنده قرعه‌کشی مشخص شد!</b>\n"
                    f"جایزه: {escape(prize)}\n"
                    f"برنده: <b>{escape(winner_display_name or '')}</b>\n"
                    f"شناسه تلگرام: <code>{winner_user_id}</code>\n"
                    f"شرکت‌کنندگان: {participant_count}"
                )
            try:
                await bot.send_message(channel_id, announcement, parse_mode="HTML")
            except TelegramAPIError:
                logger.exception("Could not announce raffle result: raffle_id=%s", raffle_id)
                async with self._sessions.begin() as session:
                    raffle = await session.get(Raffle, raffle_id)
                    if raffle is not None:
                        raffle.status = "failed"
            else:
                async with self._sessions.begin() as session:
                    raffle = await session.get(Raffle, raffle_id)
                    if raffle is not None:
                        raffle.status = "completed"
            closed += 1
        return closed
