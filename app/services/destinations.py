from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from aiogram.enums import ChatMemberStatus, ChatType
from aiogram.exceptions import TelegramAPIError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.db.models import Destination


class DestinationError(ValueError):
    """Raised when a Telegram destination is unsuitable or inaccessible."""


@dataclass(frozen=True, slots=True)
class DestinationInfo:
    id: int
    chat_id: int
    message_thread_id: int | None
    chat_type: str
    title: str
    username: str | None
    is_forum: bool
    is_active: bool


class DestinationService:
    def __init__(self, sessions: async_sessionmaker) -> None:
        self._sessions = sessions

    async def add_chat(
        self,
        bot: Any,
        *,
        added_by_user_id: int,
        chat_id: int,
        message_thread_id: int | None = None,
    ) -> DestinationInfo:
        try:
            chat = await bot.get_chat(chat_id)
            member = await bot.get_chat_member(chat_id, bot.id)
        except TelegramAPIError as exc:
            raise DestinationError(
                "به این مقصد دسترسی ندارم. مطمئن شو ربات به گروه/کانال اضافه شده است."
            ) from exc

        chat_type = self._enum_value(chat.type)
        if chat_type not in {
            ChatType.CHANNEL.value,
            ChatType.GROUP.value,
            ChatType.SUPERGROUP.value,
        }:
            raise DestinationError("فقط کانال، گروه و سوپرگروه قابل ثبت هستند.")

        member_status = self._enum_value(member.status)
        if member_status not in {
            ChatMemberStatus.CREATOR.value,
            ChatMemberStatus.ADMINISTRATOR.value,
        }:
            raise DestinationError("ربات باید در مقصد دسترسی Administrator داشته باشد.")

        if (
            chat_type == ChatType.CHANNEL.value
            and member_status == ChatMemberStatus.ADMINISTRATOR.value
            and not bool(getattr(member, "can_post_messages", False))
        ):
            raise DestinationError("ربات ادمین کانال است، اما مجوز ارسال پست ندارد.")

        is_forum = bool(getattr(chat, "is_forum", False))
        if message_thread_id is not None:
            if message_thread_id <= 0:
                raise DestinationError("شناسه Topic باید عددی مثبت باشد.")
            if not is_forum:
                raise DestinationError("Topic فقط برای سوپرگروه Forum قابل ثبت است.")

        title = (getattr(chat, "title", None) or getattr(chat, "username", None) or str(chat.id))[
            :255
        ]
        username = getattr(chat, "username", None)
        destination_key = self._destination_key(chat.id, message_thread_id)

        async with self._sessions.begin() as session:
            destination = await session.scalar(
                select(Destination).where(Destination.destination_key == destination_key)
            )
            if destination is None:
                destination = Destination(
                    destination_key=destination_key,
                    chat_id=chat.id,
                    message_thread_id=message_thread_id,
                    chat_type=chat_type,
                    title=title,
                    username=username[:64] if username else None,
                    is_forum=is_forum,
                    is_active=True,
                    added_by_user_id=added_by_user_id,
                )
                session.add(destination)
                await session.flush()
            else:
                destination.chat_type = chat_type
                destination.title = title
                destination.username = username[:64] if username else None
                destination.is_forum = is_forum
                destination.is_active = True
            result = self._to_info(destination)
        return result

    async def list_destinations(self) -> list[DestinationInfo]:
        async with self._sessions() as session:
            rows = (
                await session.scalars(
                    select(Destination).order_by(Destination.is_active.desc(), Destination.title)
                )
            ).all()
            return [self._to_info(row) for row in rows]

    async def toggle_active(self, destination_id: int) -> DestinationInfo | None:
        async with self._sessions.begin() as session:
            destination = await session.get(Destination, destination_id)
            if destination is None:
                return None
            destination.is_active = not destination.is_active
            await session.flush()
            result = self._to_info(destination)
        return result

    async def sync_bot_membership(
        self,
        *,
        chat_id: int,
        chat_type: str,
        member_status: str,
        can_post_messages: bool | None,
    ) -> int:
        is_active = member_status in {
            ChatMemberStatus.CREATOR.value,
            ChatMemberStatus.ADMINISTRATOR.value,
        }
        if (
            chat_type == ChatType.CHANNEL.value
            and member_status == ChatMemberStatus.ADMINISTRATOR.value
        ):
            is_active = bool(can_post_messages)

        async with self._sessions.begin() as session:
            rows = (
                await session.scalars(
                    select(Destination).where(Destination.chat_id == chat_id)
                )
            ).all()
            for destination in rows:
                destination.is_active = is_active
        return len(rows)

    @staticmethod
    def _destination_key(chat_id: int, message_thread_id: int | None) -> str:
        return f"{chat_id}:{message_thread_id or 0}"

    @staticmethod
    def _enum_value(value: Any) -> str:
        return str(getattr(value, "value", value))

    @classmethod
    def _to_info(cls, destination: Destination) -> DestinationInfo:
        return DestinationInfo(
            id=destination.id,
            chat_id=destination.chat_id,
            message_thread_id=destination.message_thread_id,
            chat_type=destination.chat_type,
            title=destination.title,
            username=destination.username,
            is_forum=destination.is_forum,
            is_active=destination.is_active,
        )
