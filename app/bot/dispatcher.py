from aiogram import Dispatcher

from app.bot.handlers import admins, destinations, errors, membership, start
from app.bot.isolation import BoundedEventIsolation
from app.bot.middlewares.authorization import AuthorizationMiddleware
from app.bot.storage import SQLAlchemyFSMStorage
from app.services.destinations import DestinationService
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

    dispatcher["user_service"] = user_service
    dispatcher["destination_service"] = destination_service

    # Only private Message and CallbackQuery interactions are authenticated.
    # my_chat_member is handled separately as a system update.
    dispatcher.message.outer_middleware(AuthorizationMiddleware(sessions))
    dispatcher.callback_query.outer_middleware(AuthorizationMiddleware(sessions))

    dispatcher.include_routers(
        start.router,
        admins.router,
        destinations.router,
        membership.router,
        errors.router,
    )
    return dispatcher
