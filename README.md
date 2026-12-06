# Glassi Bot

**Telegram Channel Studio** is a self-hosted Telegram publishing studio. Each owner runs an independent installation. The product is designed to work through Telegram Bot Chat without requiring a domain or Mini App.

> **Current status: Phase 1 / core engine in progress.** The repository includes the project foundation, secure configuration, database migrations, persistent FSM, Owner/Admin authorization, a Persian control menu, verified destination registration, membership synchronization, health endpoints, backup tooling, tests, and CI. Message composition, publishing, scheduling, and giveaways remain future phases.

## Architecture baseline

- Python 3.11+
- aiogram 3.x; polling is the initial runtime mode
- One Python process and one asyncio event loop
- SQLAlchemy 2 async; SQLite + WAL by default, PostgreSQL through `DATABASE_URL`
- Alembic migrations; application startup does not silently mutate the schema
- Pydantic Settings; secrets are read from environment / `.env`
- Fernet helper for future encrypted provider credentials
- Optional FastAPI health API in the same event loop
- Persistent FSM state/data stored in the database; no production `MemoryStorage`

See [architecture](docs/architecture.md), [development](docs/development.md), [Bot-only installation](docs/deployment-bot-only.md), [Docker deployment](docs/deployment-docker.md), and [backup/restore](docs/operations/backup-and-restore.md).

## Quick start (Windows PowerShell)

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -e ".[dev,web]"
Copy-Item .env.example .env
```

Set `TELEGRAM_BOT_TOKEN` in `.env` using a token obtained from BotFather, and set `OWNER_TELEGRAM_ID` to your numeric Telegram user ID. Do not send the bot token in chat or commit either value. The owner account is bootstrapped on first start; all other users are denied until the owner adds them. Use `/admins`, `/admin_add USER_ID` and `/admin_remove USER_ID` for access management. Use `/destinations` and `/add_destination CHAT_ID [THREAD_ID]` to manage verified destinations and Forum Topics. Then run:

```powershell
python -m app --check-config
alembic upgrade head
python -m app
```

## Quick start (Linux)

```bash
python3.11 -m venv .venv
. .venv/bin/activate
python -m pip install --upgrade pip
pip install -e '.[dev,web]'
cp .env.example .env
chmod 600 .env
$EDITOR .env
python -m app --check-config
alembic upgrade head
python -m app
```

## Quality checks

```bash
ruff check .
ruff format --check .
pip-audit
pytest --cov -W error::ResourceWarning
```

The CI workflow runs these checks and verifies that the Alembic migration can be applied to a fresh SQLite database.

## Resource budget

The initial deployment budget is **512 MiB RAM, 0.5 CPU, and 64 PIDs**. These are starting limits, not measured guarantees. The current implementation also limits concurrent Telegram update handling and FSM payload size. Measure the complete host alongside any existing workload before deploying.

## Security

- `.env`, databases, runtime data, and backups are ignored by Git.
- No real Telegram token or Fernet key belongs in source control.
- The optional web server is disabled by default and binds to `127.0.0.1` by default.
- The app does not install itself, change ports, or modify Caddy/Nginx/Apache.
- Apply migrations explicitly before starting the application.

See [SECURITY.md](SECURITY.md) for reporting guidance.
