from __future__ import annotations

import asyncio
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from weakref import WeakValueDictionary

from aiogram.fsm.storage.base import BaseEventIsolation, StorageKey


class BoundedEventIsolation(BaseEventIsolation):
    """Per-key in-process locks without an unbounded lock registry.

    Locks are weakly retained: a lock remains alive while a handler is using
    or waiting for it, then becomes collectible after the key is idle. This
    is suitable for the single-process runtime; it is not a distributed lock.
    """

    def __init__(self) -> None:
        self._locks: WeakValueDictionary[StorageKey, asyncio.Lock] = WeakValueDictionary()

    @asynccontextmanager
    async def lock(self, key: StorageKey) -> AsyncGenerator[None, None]:
        lock = self._locks.get(key)
        if lock is None:
            lock = asyncio.Lock()
            self._locks[key] = lock
        async with lock:
            yield

    async def close(self) -> None:
        self._locks.clear()
