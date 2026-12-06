# Development guide

## Requirements

- Python 3.11 or newer
- Git
- Optional: a local Telegram bot token for end-to-end Bot API checks

## Setup

```bash
python3.11 -m venv .venv
. .venv/bin/activate
python -m pip install --upgrade pip
pip install -e '.[dev,web]'
cp .env.example .env
```

Set `TELEGRAM_BOT_TOKEN` and your numeric `OWNER_TELEGRAM_ID` locally. Keep `.env` out of Git. `python -m app --check-config` validates configuration without contacting Telegram.

## Database lifecycle

```bash
alembic upgrade head
alembic current
alembic downgrade -1  # only during controlled development / after a backup
```

The application deliberately does not run migrations at startup. This prevents a process restart from silently modifying production schema.

## Checks

```bash
ruff check .
ruff format --check .
pip-audit
pytest --cov -W error::ResourceWarning
```

Before opening a pull request, inspect the diff, run checks locally, and confirm no `.env`, token, database, or backup file is included.

## Change discipline

1. Work on a feature branch.
2. Add or update tests with each behavior change.
3. Keep migrations additive and review downgrade behavior.
4. Do not add a new long-running process or worker without measuring CPU/RAM impact.
5. Never run MirzaBot or PasarGuard installers on the application host.
