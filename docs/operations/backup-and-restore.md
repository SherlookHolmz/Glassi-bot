# SQLite backup and restore

## Backup

The `glassi-backup` utility uses SQLite's online backup API, so it takes a consistent snapshot while the database may be open in WAL mode. It then runs `PRAGMA integrity_check` and sets restrictive file permissions on POSIX systems.

```bash
python -m scripts.backup_sqlite --database-url 'sqlite+aiosqlite:////var/lib/glassi-bot/glassi.db' --output-dir /var/backups/glassi-bot
```

Store backups outside the application directory, encrypt them at rest where possible, restrict access, and copy a second version off-host. Establish retention and test restore periodically. The utility intentionally supports SQLite only; PostgreSQL needs `pg_dump` and a separate tested procedure.

## Restore

1. Stop the Glassi Bot service cleanly; do not restore over a live database.
2. Verify the backup with `sqlite3 backup-file 'PRAGMA integrity_check;'` and confirm it returns `ok`.
3. Preserve the current database, including any `-wal` and `-shm` sidecars, in a timestamped rollback directory.
4. Replace the database file with the verified backup using the correct service ownership and restrictive permissions.
5. Start the service and check logs, `/health/ready` if enabled, and a real bot update.

Never delete a WAL file from an active database. A restore is a controlled maintenance operation; this project does not perform it automatically.
