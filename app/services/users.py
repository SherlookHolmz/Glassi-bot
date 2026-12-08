from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.db.models import UserAccount, UserRole


class OwnerConfigurationError(RuntimeError):
    """Raised when the configured owner conflicts with persisted ownership."""


@dataclass(frozen=True, slots=True)
class UserIdentity:
    id: int
    telegram_user_id: int
    role: UserRole
    username: str | None
    first_name: str
    last_name: str | None
    language: str = "fa"


class UserService:
    def __init__(
        self,
        sessions: async_sessionmaker,
        owner_telegram_id: int,
    ) -> None:
        if owner_telegram_id <= 0:
            raise ValueError("Owner Telegram user ID must be positive")
        self._sessions = sessions
        self.owner_telegram_id = owner_telegram_id

    async def ensure_owner(self) -> UserIdentity:
        """Idempotently bootstrap the configured owner; reject owner drift."""
        async with self._sessions.begin() as session:
            owner_rows = list(
                (
                    await session.scalars(
                        select(UserAccount).where(UserAccount.role == UserRole.OWNER.value)
                    )
                ).all()
            )
            if any(row.telegram_user_id != self.owner_telegram_id for row in owner_rows):
                raise OwnerConfigurationError(
                    "The configured OWNER_TELEGRAM_ID conflicts with an existing owner record"
                )
            if len(owner_rows) > 1:
                raise OwnerConfigurationError("More than one owner record exists")

            account = await session.scalar(
                select(UserAccount).where(UserAccount.telegram_user_id == self.owner_telegram_id)
            )
            if account is None:
                account = UserAccount(
                    telegram_user_id=self.owner_telegram_id,
                    role=UserRole.OWNER.value,
                    first_name="Owner",
                    is_active=True,
                )
                session.add(account)
                await session.flush()
            else:
                account.role = UserRole.OWNER.value
                account.is_active = True
            identity = self._identity(account)
        return identity

    async def get_identity(self, telegram_user_id: int) -> UserIdentity | None:
        async with self._sessions() as session:
            account = await session.scalar(
                select(UserAccount).where(
                    UserAccount.telegram_user_id == telegram_user_id,
                    UserAccount.is_active.is_(True),
                )
            )
            return self._identity(account) if account is not None else None

    async def set_language(self, telegram_user_id: int, language: str) -> UserIdentity:
        if language not in {"fa", "en"}:
            raise ValueError("Language must be either 'fa' or 'en'")
        async with self._sessions.begin() as session:
            account = await session.scalar(
                select(UserAccount).where(
                    UserAccount.telegram_user_id == telegram_user_id,
                    UserAccount.is_active.is_(True),
                )
            )
            if account is None:
                raise LookupError("Active user account not found")
            account.language = language
            await session.flush()
            identity = self._identity(account)
        return identity

    async def touch_profile(
        self,
        telegram_user_id: int,
        *,
        username: str | None,
        first_name: str,
        last_name: str | None,
    ) -> UserIdentity | None:
        async with self._sessions.begin() as session:
            account = await session.scalar(
                select(UserAccount).where(
                    UserAccount.telegram_user_id == telegram_user_id,
                    UserAccount.is_active.is_(True),
                )
            )
            if account is None:
                return None
            account.username = username[:64] if username else None
            account.first_name = first_name[:128] if first_name else ""
            account.last_name = last_name[:128] if last_name else None
            await session.flush()
            identity = self._identity(account)
        return identity

    async def add_admin(self, telegram_user_id: int, *, added_by_user_id: int) -> bool:
        if not 0 < telegram_user_id <= 4_503_599_627_370_495:
            raise ValueError("Telegram user ID is outside the supported range")
        if telegram_user_id == self.owner_telegram_id:
            raise ValueError("The configured owner cannot be added as an admin")

        async with self._sessions.begin() as session:
            account = await session.scalar(
                select(UserAccount).where(UserAccount.telegram_user_id == telegram_user_id)
            )
            if account is not None and account.role == UserRole.OWNER.value:
                raise OwnerConfigurationError("An owner account cannot be demoted or replaced")
            if account is not None:
                changed = not account.is_active or account.role != UserRole.ADMIN.value
                account.role = UserRole.ADMIN.value
                account.is_active = True
                account.added_by_user_id = added_by_user_id
            else:
                session.add(
                    UserAccount(
                        telegram_user_id=telegram_user_id,
                        role=UserRole.ADMIN.value,
                        first_name="Admin",
                        is_active=True,
                        added_by_user_id=added_by_user_id,
                    )
                )
                changed = True
        return changed

    async def remove_admin(self, telegram_user_id: int) -> bool:
        if telegram_user_id == self.owner_telegram_id:
            raise ValueError("The owner account cannot be removed")
        async with self._sessions.begin() as session:
            account = await session.scalar(
                select(UserAccount).where(UserAccount.telegram_user_id == telegram_user_id)
            )
            if account is None or account.role != UserRole.ADMIN.value or not account.is_active:
                return False
            account.is_active = False
        return True

    async def list_admins(self) -> list[UserIdentity]:
        async with self._sessions() as session:
            rows = (
                await session.scalars(
                    select(UserAccount)
                    .where(
                        UserAccount.role == UserRole.ADMIN.value,
                        UserAccount.is_active.is_(True),
                    )
                    .order_by(UserAccount.created_at, UserAccount.id)
                )
            ).all()
            return [self._identity(row) for row in rows]

    @staticmethod
    def _identity(account: UserAccount) -> UserIdentity:
        return UserIdentity(
            id=account.id,
            telegram_user_id=account.telegram_user_id,
            role=UserRole(account.role),
            username=account.username,
            first_name=account.first_name,
            last_name=account.last_name,
            language=account.language if account.language in {"fa", "en"} else "fa",
        )
