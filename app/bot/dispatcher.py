from aiogram import Dispatcher

from app.bot.handlers import admins, ai_assistant, destinations, membership, raffles, start, studio
from app.bot.handlers.errors import unhandled_update_error
from app.bot.isolation import BoundedEventIsolation
from app.bot.middlewares.authorization import AuthorizationMiddleware
from app.bot.storage import SQLAlchemyFSMStorage
from app.config import get_settings
from app.services.destinations import DestinationService
from app.services.gemini import GeminiService
from app.services.publishing import PublishingService
from app.services.raffles import RaffleService
from app.services.scheduled_publishing import ScheduledPublishService
from app.services.studio import MessageStudioService
from app.services.users import UserService


def build_dispatcher(
    storage: SQLAlchemyFSMStorage,
    sessions,
    owner_telegram_id: int,
) -> Dispatcher:
    dispatcher = Dispatcher(
        storage=storage,
        events_isolation=BoundedEventIsolation(),
    )
    user_service = UserService(sessions, owner_telegram_id)
    destination_service = DestinationService(sessions)
    studio_service = MessageStudioService(sessions)
    publishing_service = PublishingService(sessions)
    scheduled_publish_service = ScheduledPublishService(sessions, publishing_service)
    raffle_service = RaffleService(sessions)
    gemini_service = GeminiService(get_settings())

    dispatcher["user_service"] = user_service
    dispatcher["destination_service"] = destination_service
    dispatcher["studio_service"] = studio_service
    dispatcher["publishing_service"] = publishing_service
    dispatcher["scheduled_publish_service"] = scheduled_publish_service
    dispatcher["raffle_service"] = raffle_service
    dispatcher["gemini_service"] = gemini_service
    # Dispatcher-level handler catches exceptions from every sibling router.
    dispatcher.errors.register(unhandled_update_error)

    # Only private Message and CallbackQuery interactions are authenticated.
    # my_chat_member is handled separately as a system update.
    dispatcher.message.outer_middleware(AuthorizationMiddleware(sessions))
    dispatcher.callback_query.outer_middleware(AuthorizationMiddleware(sessions))

    dispatcher.include_routers(
        raffles.router,
        start.router,\n        ai_assistant.router,
        admins.router,
        studio.router,
        destinations.router,
        membership.router,
    )
    return dispatcher
