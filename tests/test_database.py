import os
import stat

import pytest
from sqlalchemy import text


@pytest.mark.asyncio
async def test_database_is_reachable_and_sqlite_wal_is_enabled(database):
    await database.ping()
    async with database.engine.connect() as connection:
        journal_mode = await connection.scalar(text("PRAGMA journal_mode"))
    assert journal_mode.lower() == "wal"


@pytest.mark.asyncio
async def test_database_creates_parent_directory_for_sqlite_file(tmp_path):
    from app.db.session import Database

    nested_path = tmp_path / "private" / "nested" / "glassi.db"
    database = Database(f"sqlite+aiosqlite:///{nested_path}")
    try:
        assert nested_path.parent.is_dir()
        assert nested_path.is_file()
    finally:
        await database.dispose()


@pytest.mark.asyncio
async def test_new_sqlite_database_uses_restrictive_file_permissions(tmp_path):
    from app.db.session import Database

    if os.name != "posix":
        pytest.skip("POSIX file mode assertion")
    database_path = tmp_path / "private-data" / "glassi.db"
    database = Database(f"sqlite+aiosqlite:///{database_path}")
    try:
        assert stat.S_IMODE(database_path.parent.stat().st_mode) & 0o077 == 0
        assert stat.S_IMODE(database_path.stat().st_mode) & 0o077 == 0
    finally:
        await database.dispose()


@pytest.mark.asyncio
async def test_in_memory_sqlite_database_skips_directory_creation():
    from app.db.session import Database

    database = Database("sqlite+aiosqlite:///:memory:")
    await database.ping()
    await database.dispose()
