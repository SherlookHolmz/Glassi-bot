# Glassi Bot

**Telegram Channel Studio — a self-hosted Telegram publishing assistant**

[🇮🇷 فارسی](README.fa.md) · [🇬🇧 English](README.en.md) · [Project home](README.md)

## One-command easy installation

On an Ubuntu or Debian server running systemd, run:

```bash
curl -fsSL https://raw.githubusercontent.com/SherlookHolmz/Glassi-bot/feature/easy-installer/install.sh -o /tmp/glassi-install.sh && { if [ "$(id -u)" -eq 0 ]; then bash /tmp/glassi-install.sh; else sudo bash /tmp/glassi-install.sh; fi; }
```

[Download the easy installer directly](https://raw.githubusercontent.com/SherlookHolmz/Glassi-bot/feature/easy-installer/install.sh)

> Run this in the server's terminal, not in Telegram. The installer is interactive, so keep the terminal open.

## What will the installer ask for?

Only two values:

1. **Telegram bot token** — get it from [@BotFather](https://t.me/BotFather). The token is hidden while you type it.
2. **Owner's numeric Telegram ID** — get it from [@userinfobot](https://t.me/userinfobot). Enter the numeric ID, not a username.

The installer generates the encryption key and prepares the database, Python environment, dependencies, and background service automatically. Never share your token or commit it to GitHub.

## What does the installer do?

- Checks the operating system and required tools.
- Installs Git and Python virtual-environment support when needed.
- Downloads the project source.
- Creates an isolated Python environment and installs dependencies.
- Creates a restricted system account for the bot.
- Generates the Fernet encryption key.
- Stores secrets in a permission-restricted configuration file.
- Applies database migrations.
- Installs and enables a systemd service to start the bot automatically.

## After installation

Open your bot in Telegram and send `/start`.

Useful service commands:

| Task | Command |
|---|---|
| Check status | `sudo systemctl status glassi-bot` |
| Follow live logs | `sudo journalctl -u glassi-bot -f` |
| Restart | `sudo systemctl restart glassi-bot` |
| Stop | `sudo systemctl stop glassi-bot` |

## Important notes

- Currently supported: Ubuntu and Debian with systemd.
- No domain, TLS certificate, or inbound port is required; the bot uses Telegram Long Polling.
- The installer is designed not to alter Apache, Nginx, MySQL, firewall rules, or unrelated services.
- Configuration and database files are stored in separate server paths.
- If an unrelated installation directory or same-named service is detected, installation stops to avoid overwriting it.
- This installer is under testing. Try it on a disposable server before using it on a production host.

## More documentation

- [Easy installation details](docs/easy-install.md)
- [Architecture](docs/architecture.md)
- [Backup and restore](docs/operations/backup-and-restore.md)
- [Security policy](SECURITY.md)
