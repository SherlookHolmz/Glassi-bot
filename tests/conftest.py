from __future__ import annotations

import pytest_asyncio

from app.db import models  # noqa: F401 - register model metadata
from app.db.base import Base
from app.db.session import Database


@pytest_asyncio.fixture
async def database(tmp_path):
    db_path = tmp_path / "test.db"
    database = Database(f"sqlite+aiosqlite:///{db_path}")
    async with database.engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    yield database
    await database.dispose()
