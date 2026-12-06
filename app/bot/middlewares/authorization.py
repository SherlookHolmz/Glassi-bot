from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

from aiogram.enums import ChatType
from aiogram.types import CallbackQuery, Message
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.db.models import UserAccount, UserRole
from app.services.users import UserIdentity


class AuthorizationMiddleware:
    """Allow only active Owner/Admin accounts to use the private control bot."""

    def __init__(self, sessions: async_sessionmaker) -> None:
        self._sessions = sessions

    async def __call__(
        self,
        handler: Callable[[Any, dict[str, Any]], Awaitable[Any]],
        event: Message | CallbackQuery,
        data: dict[str, Any],
    ) -> Any:
        sender = event.from_user
        if sender is None:
            return None

        if isinstance(event, Message):
            chat = event.chat
        else:
            chat = event.message.chat if event.message is not None else None

        if chat is None or chat.type != ChatType.PRIVATE:
            if isinstance(event, Message):
                await event.answer("برای مدیریت Glassi Bot از گفت‌وگوی خصوصی ربات استفاده کن.")
            else:
                await event.answer(
                    "مدیریت فقط در گفت‌وگوی خصوصی ربات فعال است.",
                    show_alert=True,
                )
            return None

        async with self._sessions.begin() as session:
            account = await session.scalar(
                select(UserAccount).where(
                    UserAccount.telegram_user_id == sender.id,
                    UserAccount.is_active.is_(True),
                )
            )
            if account is None:
                identity = None
            else:
                account.username = sender.username[:64] if sender.username else None
                account.first_name = sender.first_name[:128] if sender.first_name else ""
                account.last_name = sender.last_name[:128] if sender.last_name else None
                identity = UserIdentity(
                    id=account.id,
                    telegram_user_id=account.telegram_user_id,
                    role=UserRole(account.role),
                    username=account.username,
                    first_name=account.first_name,
                    last_name=account.last_name,
                )

        if identity is None:
            if isinstance(event, Message):
                await event.answer(
                    "این ربات خصوصی است و دسترسی شما هنوز توسط مالک فعال نشده است."
                )
            else:
                await event.answer("دسترسی شما فعال نیست.", show_alert=True)
            return None

        data["actor"] = identity
        return await handler(event, data)
