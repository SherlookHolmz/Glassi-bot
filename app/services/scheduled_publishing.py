from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
import logging
import secrets
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.db.models import Destination, ScheduledPublish, UserAccount, UserRole
from app.services.publishing import PublishingService
from app.services.studio import MessageStudioService
from app.services.studio_validation import ValidationError
from app.services.users import UserIdentity

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class ScheduledPublishInfo:
    id: int
    draft_id: int
    run_at: datetime
    destination_count: int
    status: str


class ScheduledPublishService:
    """Durable one-shot publish queue; no in-memory timer is authoritative."""

    def __init__(self, sessions: async_sessionmaker, publishing: PublishingService) -> None:
        self._sessions = sessions
        self._publishing = publishing

    async def schedule(
        self,
        actor: UserIdentity,
        *,
        draft_id: int,
        destination_ids: list[int],
        run_at: datetime,
    ) -> ScheduledPublishInfo:
        now = datetime.now(UTC)
        if run_at.tzinfo is None:
            raise ValidationError("زمان انتشار باید دارای منطقه زمانی معتبر باشد.")
        if run_at <= now or run_at > now + timedelta(days=365):
            raise ValidationError("زمان انتشار باید بین چند ثانیه تا حداکثر یک سال آینده باشد.")
        clean_ids = list(dict.fromkeys(destination_ids))
        if not clean_ids or any(type(value) is not int or value <= 0 for value in clean_ids):
            raise ValidationError("حداقل یک مقصد معتبر انتخاب کن.")

        async with self._sessions.begin() as session:
            draft = await session.scalar(MessageStudioService._draft_query(actor, draft_id))
            if draft is None:
                raise ValidationError("پیش‌نویس پیدا نشد یا دسترسی به آن مجاز نیست.")
            from app.services.studio import MessageStudioService as Studio

            draft_info = Studio._to_draft_info(draft)
            self._publishing.validate_draft_for_publish(draft_info)
            destinations = list(
                (
                    await session.scalars(
                        select(Destination).where(Destination.id.in_(clean_ids))
                    )
                ).all()
            )
            by_id = {item.id: item for item in destinations}
            for destination_id in clean_ids:
                item = by_id.get(destination_id)
                if item is None or not item.is_active:
                    raise ValidationError("یکی از مقصدهای انتخابی پیدا نشد یا غیرفعال است.")
            row = ScheduledPublish(
                draft_id=draft_id,
                created_by_user_id=actor.id,
                destination_ids_json=clean_ids,
                run_at=run_at.astimezone(UTC),
                batch_key=f"scheduled_{secrets.token_hex(16)}",
                status="pending",
            )
            session.add(row)
            await session.flush()
            return ScheduledPublishInfo(
                id=row.id,
                draft_id=row.draft_id,
                run_at=row.run_at,
                destination_count=len(clean_ids),
                status=row.status,
            )

    async def recover_interrupted(self) -> int:
        """Return claimed jobs to the queue after an unclean process shutdown."""
        async with self._sessions.begin() as session:
            result = await session.execute(
                update(ScheduledPublish)
                .where(ScheduledPublish.status == "sending")
                .values(status="pending")
            )
            return result.rowcount or 0

    async def process_due(self, bot: Any, *, limit: int = 10) -> int:
        processed = 0
        for _ in range(limit):
            async with self._sessions.begin() as session:
                now = datetime.now(UTC).replace(tzinfo=None)
                row = await session.scalar(
                    select(ScheduledPublish)
                    .where(
                        ScheduledPublish.status == "pending",
                        ScheduledPublish.run_at <= now,
                    )
                    .order_by(ScheduledPublish.run_at, ScheduledPublish.id)
                    .limit(1)
                )
                if row is None:
                    break
                claim = await session.execute(
                    update(ScheduledPublish)
                    .where(
                        ScheduledPublish.id == row.id,
                        ScheduledPublish.status == "pending",
                    )
                    .values(status="sending")
                )
                if claim.rowcount != 1:
                    continue
                job_id = row.id

            try:
                async with self._sessions() as session:
                    job = await session.get(ScheduledPublish, job_id)
                    account = (
                        await session.get(UserAccount, job.created_by_user_id)
                        if job is not None
                        else None
                    )
                    if job is None or account is None or not account.is_active:
                        raise ValidationError("مالک پیام زمان‌بندی‌شده دیگر فعال نیست.")
                    actor = UserIdentity(
                        id=account.id,
                        telegram_user_id=account.telegram_user_id,
                        role=UserRole(account.role),
                        username=account.username,
                        first_name=account.first_name,
                        last_name=account.last_name,
                        language=account.language,
                    )
                    draft_id = job.draft_id
                    destination_ids = list(job.destination_ids_json)
                    batch_key = job.batch_key

                result = await self._publishing.publish_draft(
                    bot,
                    actor=actor,
                    draft_id=draft_id,
                    destination_ids=destination_ids,
                    batch_key=batch_key,
                )
                status = result.status.value
                if status == "completed":
                    final_status = "completed"
                elif status == "partial":
                    final_status = "partial"
                else:
                    final_status = "failed"
                error = None if final_status == "completed" else (
                    f"نتیجه انتشار: {status}"
                )
            except Exception as exc:
                logger.exception("Scheduled publish failed: job_id=%s", job_id)
                final_status = "failed"
                error = str(exc)[:1000]

            async with self._sessions.begin() as session:
                row = await session.get(ScheduledPublish, job_id)
                if row is not None and row.status == "sending":
                    row.status = final_status
                    row.error_message = error
            processed += 1
        return processed
