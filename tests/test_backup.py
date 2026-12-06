import os
import sqlite3
import stat
from contextlib import closing

import pytest
from sqlalchemy import create_engine, text

from scripts.backup_sqlite import backup_sqlite, sqlite_path_from_url
import scripts.backup_sqlite as backup_module


def test_sqlite_path_from_url(tmp_path):
    url = f"sqlite+aiosqlite:///{tmp_path / 'glassi.db'}"
    assert sqlite_path_from_url(url) == tmp_path / "glassi.db"


def test_backup_uses_sqlite_snapshot_and_checks_integrity(tmp_path):
    source = tmp_path / "source.db"
    engine = create_engine(f"sqlite:///{source}")
    with engine.begin() as connection:
        connection.execute(text("CREATE TABLE sample (value TEXT NOT NULL)"))
        connection.execute(text("INSERT INTO sample (value) VALUES ('preserved')"))
    engine.dispose()

    result = backup_sqlite(source, tmp_path / "backups")
    with closing(sqlite3.connect(result)) as connection:
        assert connection.execute("SELECT value FROM sample").fetchone()[0] == "preserved"
        assert connection.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    if os.name == "posix":
        assert stat.S_IMODE(result.stat().st_mode) == 0o600
        assert stat.S_IMODE(result.parent.stat().st_mode) & 0o077 == 0


def test_backup_rejects_missing_database(tmp_path):
    with pytest.raises(FileNotFoundError):
        backup_sqlite(tmp_path / "missing.db", tmp_path / "backups")


def test_backup_rejects_postgresql_url():
    with pytest.raises(ValueError, match="SQLite only"):
        sqlite_path_from_url("postgresql+asyncpg://user:pass@localhost/db")


def test_backup_failure_removes_partial_output(tmp_path, monkeypatch):
    source = tmp_path / "source.db"
    source.touch()
    output_dir = tmp_path / "backups"
    calls = []

    class FakeCursor:
        def fetchone(self):
            return ("database disk image is malformed",)

    class FakeConnection:
        def __init__(self):
            self.closed = False

        def close(self):
            self.closed = True

        def backup(self, _destination):
            return None

        def execute(self, _statement):
            return FakeCursor()

        def commit(self):
            return None

    def fake_connect(*_args, **_kwargs):
        connection = FakeConnection()
        calls.append(connection)
        return connection

    monkeypatch.setattr(backup_module.sqlite3, "connect", fake_connect)

    with pytest.raises(RuntimeError, match="integrity check failed"):
        backup_sqlite(source, output_dir)

    assert len(calls) == 2
    assert all(connection.closed for connection in calls)
    assert list(output_dir.iterdir()) == []
