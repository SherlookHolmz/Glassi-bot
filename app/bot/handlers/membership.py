from __future__ import annotations

import logging

from aiogram import Router
from aiogram.types import ChatMemberUpdated

from app.services.destinations import DestinationService

router = Router(name="membership")
logger = logging.getLogger(__name__)


@router.my_chat_member()
async def bot_membership_changed(
    event: ChatMemberUpdated,
    destination_service: DestinationService,
) -> None:
    member = event.new_chat_member
    status = str(getattr(member.status, "value", member.status))
    can_post = getattr(member, "can_post_messages", None)
    chat_type = str(getattr(event.chat.type, "value", event.chat.type))
    affected = await destination_service.sync_bot_membership(
        chat_id=event.chat.id,
        chat_type=chat_type,
        member_status=status,
        can_post_messages=can_post,
    )
    logger.info(
        "Bot membership changed for chat_id=%s status=%s affected_destinations=%s",
        event.chat.id,
        status,
        affected,
    )
