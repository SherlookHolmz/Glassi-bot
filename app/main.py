from __future__ import annotations

import argparse
import asyncio
import json
import logging
from collections.abc import Sequence

from aiogram import Bot, Dispatcher

from app.bot.dispatcher import build_dispatcher
from app.bot.storage import SQLAlchemyFSMStorage
from app.config import Settings, get_settings
from app.core.logging import configure_logging
from app.db.session import Database
from app.i18n import I18nRequestMiddleware
from app.services.users import UserService

logger = logging.getLogger(__name__)


async def scheduled_publish_worker(bot: Bot, service, raffle_service) -> None:
    """Poll durable queues; the database, not this loop, owns scheduled state."""
    while True:
        try:
            await service.process_due(bot)
            await raffle_service.process_due(bot)
        except Exception:
            logger.exception("Background publishing/raffle worker iteration failed")
        await asyncio.sleep(1)


async def ensure_owner_account(sessions, owner_telegram_id: int) -> None:
    await UserService(sessions, owner_telegram_id).ensure_owner()


async def run_application(settings: Settings) -> None:
    if not settings.has_bot_token:
        raise RuntimeError(
            "TELEGRAM_BOT_TOKEN is missing. Set it in the local .env file; never commit it."
        )
    if settings.owner_telegram_id is None:
        raise RuntimeError(
            "OWNER_TELEGRAM_ID is missing. Set your numeric Telegram user ID in .env."
        )
    owner_telegram_id = settings.owner_telegram_id

    configure_logging(settings.log_level)
    database = Database(settings.database_url)
    storage: SQLAlchemyFSMStorage | None = None
    bot: Bot | None = None
    dispatcher: Dispatcher | None = None
    server = None
    server_task: asyncio.Task[None] | None = None
    polling_task: asyncio.Task[None] | None = None
    scheduled_task: asyncio.Task[None] | None = None

    try:
        await database.ping()
        await ensure_owner_account(database.sessions, owner_telegram_id)
        storage = SQLAlchemyFSMStorage(
            database.sessions,
            max_data_bytes=settings.fsm_max_data_bytes,
        )
        dispatcher = build_dispatcher(storage, database.sessions, owner_telegram_id)

        # Recover interrupted publish batches before accepting new Telegram updates.
        # This is intentionally a single startup pass in the single-process runtime.
        recovered_batches = await dispatcher["publishing_service"].recover_interrupted_sends()
        recovered_schedules = await dispatcher["scheduled_publish_service"].recover_interrupted()
        if recovered_schedules:
            logger.warning(
                "Recovered interrupted scheduled publishes: count=%s",
                recovered_schedules,
            )
        if recovered_batches:
            logger.warning(
                "Recovered interrupted publish batches: count=%s",
                recovered_batches,
            )

        bot = Bot(token=settings.telegram_bot_token.get_secret_value())  # type: ignore[union-attr]
        bot.session.middleware(I18nRequestMiddleware())
        scheduled_task = asyncio.create_task(
            scheduled_publish_worker(
                bot,
                dispatcher["scheduled_publish_service"],
                dispatcher["raffle_service"],
            ),
            name="glassi-scheduled-publishing",
        )

        if settings.web_enabled:
            import uvicorn

            from app.api.health import create_health_app

            server = uvicorn.Server(
                uvicorn.Config(
                    create_health_app(database),
                    host=settings.web_host,
                    port=settings.web_port,
                    loop="asyncio",
                    log_config=None,
                    access_log=False,
                )
            )
            server_task = asyncio.create_task(server.serve(), name="glassi-health-api")

        polling_task = asyncio.create_task(
            dispatcher.start_polling(
                bot,
                polling_timeout=settings.polling_timeout,
                tasks_concurrency_limit=settings.max_concurrent_updates,
                tasks_shutdown_timeout=settings.shutdown_timeout_seconds,
                # Uvicorn owns process signals when its server is enabled; avoid
                # registering a second competing SIGINT/SIGTERM handler in aiogram.
                handle_signals=server_task is None,
                close_bot_session=False,
            ),
            name="glassi-telegram-polling",
        )

        if server_task is None:
            await polling_task
        else:
            done, _pending = await asyncio.wait(
                {polling_task, server_task},
                return_when=asyncio.FIRST_COMPLETED,
            )
            if server_task in done:
                server_task.result()
                if not polling_task.done():
                    await dispatcher.stop_polling()
            else:
                polling_task.result()
    finally:
        try:
            if server is not None:
                server.should_exit = True

            if polling_task is not None and not polling_task.done():
                try:
                    if dispatcher is not None:
                        await dispatcher.stop_polling()
                    else:
                        polling_task.cancel()
                except RuntimeError:
                    polling_task.cancel()
                except Exception:
                    logger.exception("Error while requesting Telegram polling shutdown")
                    polling_task.cancel()

            if scheduled_task is not None and not scheduled_task.done():
                scheduled_task.cancel()
            background_tasks = [
                task
                for task in (server_task, polling_task, scheduled_task)
                if task is not None
            ]
            if background_tasks:
                results = await asyncio.gather(*background_tasks, return_exceptions=True)
                for result in results:
                    if isinstance(result, BaseException) and not isinstance(
                        result, asyncio.CancelledError
                    ):
                        logger.error("Background task exited with an exception: %r", result)
        finally:
            try:
                if bot is not None:
                    await bot.session.close()
            finally:
                try:
                    if storage is not None:
                        await storage.close()
                finally:
                    await database.dispose()
                    logger.info("Application shutdown complete")


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Glassi Bot")
    parser.add_argument(
        "--check-config",
        action="store_true",
        help="validate configuration without starting Telegram polling",
    )
    args = parser.parse_args(argv)
    settings = get_settings()

    if args.check_config:
        print(
            json.dumps(
                {
                    "status": "valid",
                    "environment": settings.app_env,
                    "database_driver": settings.database_url.split(":", 1)[0],
                    "bot_token_configured": settings.has_bot_token,
                    "owner_id_configured": settings.has_owner_id,
                    "gemini_configured": settings.has_gemini_api_key,
                    "web_enabled": settings.web_enabled,
                },
                ensure_ascii=False,
            )
        )
        return

    asyncio.run(run_application(settings))
