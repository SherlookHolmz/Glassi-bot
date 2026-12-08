# Glassi Bot

<div align="center">

**Telegram Channel Studio — Self-hosted publishing bot**

[🇮🇷 فارسی](README.fa.md) · [🇬🇧 English](README.en.md)

**شروع سریع / Quick install**

```bash
curl -fsSL https://raw.githubusercontent.com/SherlookHolmz/Glassi-bot/feature/easy-installer/install.sh -o /tmp/glassi-install.sh && { if [ "$(id -u)" -eq 0 ]; then bash /tmp/glassi-install.sh; else sudo bash /tmp/glassi-install.sh; fi; }
```

[دانلود مستقیم نصب‌کننده / Download installer](https://raw.githubusercontent.com/SherlookHolmz/Glassi-bot/feature/easy-installer/install.sh)

</div>

---

## انتخاب زبان / Choose your language

- **[راهنمای فارسی](README.fa.md)** — نصب آسان، راه‌اندازی و مدیریت ربات به زبان فارسی.
- **[English guide](README.en.md)** — guided installation, setup, and service management.

## Project documentation

- [Architecture](docs/architecture.md)
- [Development guide](docs/development.md)
- [Bot-only deployment](docs/deployment-bot-only.md)
- [Easy installer details](docs/easy-install.md)
- [Backup and restore](docs/operations/backup-and-restore.md)
- [Security policy](SECURITY.md)

> **Note:** The easy installer is currently under review in a draft pull request. It targets Ubuntu/Debian with systemd. Review the installer and test it on a disposable server before using it on a production host.
