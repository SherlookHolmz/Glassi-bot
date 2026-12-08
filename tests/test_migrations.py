from __future__ import annotations

import os
import sqlite3
import stat
import subprocess

import pytest
import sys
from contextlib import closing

from sqlalchemy.dialects import postgresql
from sqlalchemy.schema import CreateTable

from app.db.models import (
    Destination,
    MessageDraft,
    MessageTemplate,
    PublishAttempt,
    PublishBatch,
    UserAccount,
)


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
        template_columns = {
            row[1] for row in connection.execute("PRAGMA table_info(message_templates)")
        }
        assert "media_json" in template_columns
        assert {
            "alembic_version",
            "fsm_records",
            "user_accounts",
            "destinations",
            "message_drafts",
            "message_templates",
            "publish_batches",
            "publish_attempts",
            "scheduled_publishes",
            "raffles",
            "raffle_entries",
        } <= tables
        assert connection.execute("PRAGMA journal_mode").fetchone()[0].lower() == "wal"
    if os.name == "posix":
        assert stat.S_IMODE(database_path.stat().st_mode) == 0o600

    subprocess.run(
        [sys.executable, "-m", "alembic", "downgrade", "0002_core_entities"],
        check=True,
        env=env,
        capture_output=True,
        text=True,
    )
    with closing(sqlite3.connect(database_path)) as connection:
        tables_after_downgrade = {
            row[0]
            for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")
        }
        assert "message_drafts" not in tables_after_downgrade
        assert "publish_batches" not in tables_after_downgrade
        assert {"user_accounts", "destinations"} <= tables_after_downgrade

    subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        check=True,
        env=env,
        capture_output=True,
        text=True,
    )


def test_user_language_migration_preserves_existing_user_rows(tmp_path):
    database_path = tmp_path / "legacy-user-language.db"
    env = os.environ.copy()
    env["DATABASE_URL"] = f"sqlite+aiosqlite:///{database_path}"

    subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "0003_message_studio"],
        check=True,
        env=env,
        capture_output=True,
        text=True,
    )
    with closing(sqlite3.connect(database_path)) as connection:
        connection.execute(
            "INSERT INTO user_accounts (telegram_user_id, role, first_name) VALUES (?, ?, ?)",
            (123456, "owner", "Existing Owner"),
        )
        connection.commit()

    subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        check=True,
        env=env,
        capture_output=True,
        text=True,
    )
    with closing(sqlite3.connect(database_path)) as connection:
        row = connection.execute(
            (
                "SELECT telegram_user_id, first_name, language "
                "FROM user_accounts WHERE telegram_user_id = ?"
            ),
            (123456,),
        ).fetchone()
        assert row == (123456, "Existing Owner", "auto")
        with pytest.raises(sqlite3.IntegrityError):
            connection.execute(
                "INSERT INTO user_accounts (telegram_user_id, role, first_name, language) "
                "VALUES (?, ?, ?, ?)",
                (123457, "admin", "Invalid Language", "de"),
            )


def test_boolean_server_defaults_compile_for_postgresql():
    user_sql = str(CreateTable(UserAccount.__table__).compile(dialect=postgresql.dialect()))
    destination_sql = str(CreateTable(Destination.__table__).compile(dialect=postgresql.dialect()))
    draft_sql = str(CreateTable(MessageDraft.__table__).compile(dialect=postgresql.dialect()))
    tpl_sql = str(CreateTable(MessageTemplate.__table__).compile(dialect=postgresql.dialect()))
    batch_sql = str(CreateTable(PublishBatch.__table__).compile(dialect=postgresql.dialect()))
    attempt_sql = str(CreateTable(PublishAttempt.__table__).compile(dialect=postgresql.dialect()))
    assert "DEFAULT true" in user_sql
    assert "DEFAULT true" in destination_sql
    assert "DEFAULT false" in destination_sql
    assert "DEFAULT false" in draft_sql
    assert "pin_message" not in draft_sql
    assert "pinned" not in attempt_sql
    assert "CREATE TABLE message_templates" in tpl_sql
    assert "media_json" in tpl_sql
    assert "CREATE TABLE publish_batches" in batch_sql
