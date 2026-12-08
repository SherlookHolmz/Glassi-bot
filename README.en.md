# Glassi Bot

**Telegram Channel Studio — a self-hosted Telegram publishing assistant**

[🇮🇷 فارسی](README.fa.md) · [🇬🇧 English](README.en.md) · [Project home](README.md)

## One-command easy installation

Supported hosts: Ubuntu or Debian with systemd and Python 3.11+.

Run this in your server terminal:

```bash
curl -fsSL https://raw.githubusercontent.com/SherlookHolmz/Glassi-bot/release/easy-installer-v1/install.sh -o /tmp/glassi-install.sh && { if [ "$(id -u)" -eq 0 ]; then bash /tmp/glassi-install.sh; else sudo bash /tmp/glassi-install.sh; fi; }
```

[Download the installer](https://raw.githubusercontent.com/SherlookHolmz/Glassi-bot/release/easy-installer-v1/install.sh)

The terminal wizard starts in English and lets you switch to Persian at the first prompt. Keep the terminal open until it finishes.

## What will the installer ask for?

1. **Telegram bot token** — get it from [@BotFather](https://t.me/BotFather). Input is hidden.
2. **Owner's numeric Telegram user ID** — get it from [@userinfobot](https://t.me/userinfobot). Enter the numeric ID, not a username.

The installer generates the encryption key and prepares the database, Python environment, dependencies, and background service. Never share your token or commit it to GitHub.

## What does the installer do?

- Checks the operating system, Python version, and required tools.
- Downloads the Glassi Bot source and installs Python dependencies in an isolated virtual environment.
- Creates a restricted system account for the bot.
- Keeps application source and Git metadata root-owned; the bot account cannot change the code used by future updates.
- Generates a Fernet encryption key and stores secrets in a permission-restricted environment file.
- Creates a consistent SQLite backup before database migrations when an existing default database is found.
- Applies Alembic migrations and configures a systemd service.

## After installation

Open your bot in Telegram and send `/start`. On first use, the bot detects the language setting in your Telegram profile: Persian for `fa`, English otherwise.

You can change it at any time using **🌐 Language** in the main menu or the `/language` command. Each user's choice is saved independently.

Useful service commands:

| Task | Command |
|---|---|
| Check status | `sudo systemctl status glassi-bot` |
| Follow live logs | `sudo journalctl -u glassi-bot -f` |
| Restart | `sudo systemctl restart glassi-bot` |
| Stop | `sudo systemctl stop glassi-bot` |

## Important notes

- No domain, TLS certificate, webhook, reverse proxy, or inbound port is required; the bot uses Telegram Long Polling.
- The installer does not intentionally modify Apache, Nginx, MySQL, firewall rules, or unrelated services.
- Configuration and runtime database files are stored separately from application source.
- Existing bot token and encryption key are preserved on re-installation.
- If an unrelated installation directory or same-named service is detected, installation stops to avoid overwriting it.
- Validate on a disposable Ubuntu/Debian host before production deployment. A live Telegram smoke test still requires your own bot token and an authorized Telegram account.

## More documentation

- [Easy installation details](docs/easy-install.md)
- [Architecture](docs/architecture.md)
- [Backup and restore](docs/operations/backup-and-restore.md)
- [Security policy](SECURITY.md)
