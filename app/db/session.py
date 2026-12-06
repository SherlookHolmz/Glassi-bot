from __future__ import annotations

import os
from pathlib import Path

from sqlalchemy import event, text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)


class Database:
    """Owns the async engine and session factory for one application process."""

    def __init__(self, database_url: str, *, echo: bool = False) -> None:
        url = make_url(database_url)
        connect_args: dict[str, object] = {}
        engine_options: dict[str, object] = {
            "echo": echo,
            "pool_pre_ping": True,
        }

        if url.drivername == "sqlite+aiosqlite":
            connect_args["timeout"] = 30
            read_only = url.query.get("mode") == "ro"
            self._prepare_sqlite_directory(url.database, read_only=read_only)
            if url.database not in (None, ":memory:") and not url.database.startswith("file:"):
                engine_options.update(pool_size=1, max_overflow=0)
        else:
            # Keep connection/thread pressure bounded on small single-core hosts.
            engine_options.update(pool_size=2, max_overflow=0)

        engine_options["connect_args"] = connect_args
        self.engine: AsyncEngine = create_async_engine(url, **engine_options)
        if url.drivername == "sqlite+aiosqlite":
            self._install_sqlite_pragmas()

        self.sessions = async_sessionmaker(
            self.engine,
            class_=AsyncSession,
            expire_on_commit=False,
            autoflush=False,
        )

    @staticmethod
    def _prepare_sqlite_directory(
        database: str | None,
        *,
        read_only: bool = False,
    ) -> None:
        if (
            not database
            or database == ":memory:"
            or database.startswith("file:")
            or read_only
        ):
            return

        path = Path(database).expanduser()
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        try:
            descriptor = os.open(
                path,
                os.O_CREAT | os.O_EXCL | os.O_RDWR,
                0o600,
            )
        except FileExistsError:
            # Never chmod or replace an existing database implicitly.
            return
        else:
            os.close(descriptor)

    def _install_sqlite_pragmas(self) -> None:
        @event.listens_for(self.engine.sync_engine, "connect")
        def set_sqlite_pragmas(dbapi_connection: object, _record: object) -> None:
            cursor = dbapi_connection.cursor()  # type: ignore[attr-defined]
            try:
                cursor.execute("PRAGMA foreign_keys=ON")
                cursor.execute("PRAGMA busy_timeout=5000")
                cursor.execute("PRAGMA journal_mode=WAL")
                cursor.execute("PRAGMA synchronous=NORMAL")
                cursor.execute("PRAGMA wal_autocheckpoint=1000")
            finally:
                cursor.close()

    async def ping(self) -> None:
        async with self.engine.connect() as connection:
            await connection.execute(text("SELECT 1"))

    async def dispose(self) -> None:
        await self.engine.dispose()
