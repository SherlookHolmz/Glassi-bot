# Glassi Bot

**Telegram Channel Studio — self-hosted Telegram publishing studio.**

[🇮🇷 راهنمای فارسی](README.fa.md) · [🇬🇧 English](README.md)

## Easy installation

Supported on Ubuntu/Debian with systemd and Python 3.11+.

Run this command in your server terminal:

```bash
curl -fsSL https://raw.githubusercontent.com/SherlookHolmz/Glassi-bot/release/easy-installer-v1/install.sh -o /tmp/glassi-install.sh && { if [ "$(id -u)" -eq 0 ]; then bash /tmp/glassi-install.sh; else sudo bash /tmp/glassi-install.sh; fi; }
```

The interactive terminal wizard starts in English and lets you choose Persian. It installs Glassi Bot from the stable `release/easy-installer-v1` branch.

## Telegram language

The bot detects Persian (`fa`) or English from the user's Telegram profile on first use. Every authorized user can later choose their own language from **🌐 Language** in the main menu or by sending `/language`. The preference is saved per user.

## Installation details

- Installs in `/opt/glassi-bot`; runtime data stays in `/var/lib/glassi-bot`; secrets stay in `/etc/glassi-bot`.
- Requires Python 3.11 or newer.
- Uses a dedicated, restricted Linux service account.
- Keeps application source and Git metadata root-owned.
- Preserves existing bot credentials during reinstall and backs up the default SQLite database before migrations.
- Does not configure inbound ports, web servers, firewall rules, or unrelated databases.

See [English documentation](README.en.md) and [easy installation details](docs/easy-install.md) on the release branch.
