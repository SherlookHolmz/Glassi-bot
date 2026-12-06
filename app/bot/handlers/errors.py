from __future__ import annotations

import logging

from aiogram import Router
from aiogram.types import ErrorEvent

router = Router(name="errors")
logger = logging.getLogger(__name__)
_USER_ERROR_TEXT = "یک خطای داخلی رخ داد. اطلاعات خطا ثبت شد؛ لطفاً دوباره تلاش کن."


@router.errors()
async def unhandled_update_error(event: ErrorEvent) -> bool:
    """Log unexpected handler failures and show only a generic user-facing message."""
    exception = event.exception
    update = event.update
    logger.error(
        "Unhandled Telegram update exception",
        exc_info=(type(exception), exception, exception.__traceback__),
        extra={"update_id": update.update_id},
    )

    callback = update.callback_query
    if callback is not None:
        try:
            await callback.answer(_USER_ERROR_TEXT, show_alert=True)
        except Exception:
            logger.warning(
                "Could not notify user about callback failure",
                extra={"update_id": update.update_id},
                exc_info=True,
            )
        return True

    message = update.message
    if message is not None:
        try:
            await message.answer(_USER_ERROR_TEXT)
        except Exception:
            logger.warning(
                "Could not notify user about message failure",
                extra={"update_id": update.update_id},
                exc_info=True,
            )
    return True
