import asyncio
import gc

import pytest
from aiogram.fsm.storage.base import StorageKey

from app.bot.isolation import BoundedEventIsolation


@pytest.mark.asyncio
async def test_same_storage_key_is_serialized():
    isolation = BoundedEventIsolation()
    key = StorageKey(bot_id=1, chat_id=2, user_id=3)
    order = []

    async def worker(label: str) -> None:
        async with isolation.lock(key):
            order.append(f"{label}:start")
            await asyncio.sleep(0.01)
            order.append(f"{label}:end")

    await asyncio.gather(worker("a"), worker("b"))
    assert order in (
        ["a:start", "a:end", "b:start", "b:end"],
        ["b:start", "b:end", "a:start", "a:end"],
    )


@pytest.mark.asyncio
async def test_idle_locks_are_not_retained_forever():
    isolation = BoundedEventIsolation()
    key = StorageKey(bot_id=1, chat_id=2, user_id=3)
    async with isolation.lock(key):
        assert len(isolation._locks) == 1
    gc.collect()
    assert len(isolation._locks) == 0


@pytest.mark.asyncio
async def test_close_clears_lock_registry():
    isolation = BoundedEventIsolation()
    key = StorageKey(bot_id=1, chat_id=2, user_id=3)
    async with isolation.lock(key):
        pass
    await isolation.close()
    assert len(isolation._locks) == 0
