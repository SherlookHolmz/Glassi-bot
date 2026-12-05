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
    assert nested_path.parent.is_dir()
    await database.dispose()


@pytest.mark.asyncio
async def test_in_memory_sqlite_database_skips_directory_creation():
    from app.db.session import Database

    database = Database("sqlite+aiosqlite:///:memory:")
    await database.ping()
    await database.dispose()
