from __future__ import annotations

import argparse
import os
import sqlite3
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy.engine import make_url


def sqlite_path_from_url(database_url: str) -> Path:
    url = make_url(database_url)
    if url.drivername != "sqlite+aiosqlite":
        raise ValueError("The backup utility currently supports SQLite only")
    if not url.database or url.database == ":memory:":
        raise ValueError("A file-backed SQLite database is required")
    path = Path(url.database).expanduser()
    return path if path.is_absolute() else (Path.cwd() / path).resolve()


def backup_sqlite(database_path: Path, output_dir: Path) -> Path:
    source = database_path.expanduser().resolve()
    if not source.is_file():
        raise FileNotFoundError(f"SQLite database does not exist: {source}")

    output_dir.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S.%fZ")
    destination = output_dir / f"glassi-{timestamp}.sqlite3"

    created = False
    try:
        descriptor = os.open(destination, os.O_CREAT | os.O_EXCL | os.O_RDWR, 0o600)
        os.close(descriptor)
        created = True
        with closing(
            sqlite3.connect(f"{source.as_uri()}?mode=ro", uri=True, timeout=30)
        ) as src:
            with closing(sqlite3.connect(destination, timeout=30)) as dst:
                src.backup(dst)
                dst.commit()
                result = dst.execute("PRAGMA integrity_check").fetchone()
                if result is None or result[0] != "ok":
                    raise RuntimeError("Backup integrity check failed")
        if os.name == "posix":
            destination.chmod(0o600)
        return destination
    except Exception:
        if created:
            destination.unlink(missing_ok=True)
        raise


def main() -> None:
    parser = argparse.ArgumentParser(description="Create a consistent SQLite backup for Glassi Bot")
    parser.add_argument(
        "--database-url",
        default=os.getenv("DATABASE_URL", "sqlite+aiosqlite:///./data/glassi.db"),
    )
    parser.add_argument("--output-dir", type=Path, default=Path("backups"))
    args = parser.parse_args()

    source = sqlite_path_from_url(args.database_url)
    backup = backup_sqlite(source, args.output_dir)
    print(f"Backup created and integrity-checked: {backup}")


if __name__ == "__main__":
    main()
