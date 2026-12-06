from __future__ import annotations

import os
import sqlite3
import stat
import subprocess
import sys
from contextlib import closing

from sqlalchemy.dialects import postgresql
from sqlalchemy.schema import CreateTable

from app.db.models import Destination, UserAccount


def test_initial_alembic_migrations_on_fresh_database(tmp_path):
    database_path = tmp_path / "migration-test.db"
    env = os.environ.copy()
    env["DATABASE_URL"] = f"sqlite+aiosqlite:///{database_path}"
    subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        check=True,
        env=env,
        capture_output=True,
        text=True,
    )
    with closing(sqlite3.connect(database_path)) as connection:
        tables = {
            row[0]
            for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")
        }
        assert {"alembic_version", "fsm_records", "user_accounts", "destinations"} <= tables
        assert connection.execute("PRAGMA journal_mode").fetchone()[0].lower() == "wal"
    if os.name == "posix":
        assert stat.S_IMODE(database_path.stat().st_mode) == 0o600



def test_boolean_server_defaults_compile_for_postgresql():
    user_sql = str(CreateTable(UserAccount.__table__).compile(dialect=postgresql.dialect()))
    destination_sql = str(CreateTable(Destination.__table__).compile(dialect=postgresql.dialect()))
    assert "DEFAULT true" in user_sql
    assert "DEFAULT true" in destination_sql
    assert "DEFAULT false" in destination_sql
