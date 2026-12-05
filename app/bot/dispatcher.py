from aiogram import Dispatcher
from aiogram.filters import CommandStart
from aiogram.types import Message

from app.bot.isolation import BoundedEventIsolation
from app.bot.storage import SQLAlchemyFSMStorage


def build_dispatcher(storage: SQLAlchemyFSMStorage) -> Dispatcher:
    dispatcher = Dispatcher(
        storage=storage,
        events_isolation=BoundedEventIsolation(),
    )

    @dispatcher.message(CommandStart())
    async def start_handler(message: Message) -> None:
        await message.answer(
            "سلام! به Glassi Bot خوش آمدی.\n"
            "هسته اولیه فعال است؛ "
            "پیام‌ساز در مراحل بعدی اضافه می‌شود."
        )

    return dispatcher
