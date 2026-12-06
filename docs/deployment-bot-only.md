# Bot-only deployment (initial guidance)

This is an operator guide, not an installer. It does not modify existing web servers, ports, firewall rules, or services.

## Preflight required on the target host

Before deployment, collect read-only evidence for OS/version, CPU/RAM, disk, running services, occupied ports, and the current project's service account and directories. Check the existing workload's health. Do not assume ports 80/443 are free. Do not stop or reload any existing service.

## Install in an isolated path

Create a dedicated unprivileged user and directories, for example `/opt/glassi-bot` for code and `/var/lib/glassi-bot` for data. Do not reuse another project's virtual environment or database. Keep `.env` outside the repository and restrict it to the service account (`0600` where appropriate).

Install Python 3.11+, create a project virtual environment, install the package, set `DATABASE_URL` to a file inside `/var/lib/glassi-bot`, configure `TELEGRAM_BOT_TOKEN`, `OWNER_TELEGRAM_ID` (the numeric Telegram user ID of the installation owner), and `FERNET_KEY`, then run:

```bash
alembic upgrade head
python -m app --check-config
python -m app
```

The configured owner is created idempotently at startup. Unknown users receive no management access; the owner can grant or revoke Admin access using numeric Telegram IDs. For destination registration, the bot must already be an administrator in the selected chat; channel destinations specifically require posting permission. For a forum topic, use `/add_destination CHAT_ID THREAD_ID` after selecting or locating the parent supergroup. For this phase the bot uses long polling, so no public domain, reverse proxy, or inbound Telegram webhook port is required. The optional health server defaults to disabled and loopback binding.

## systemd

A hardened example unit is provided at `deploy/systemd/glassi-bot.service`. Review paths, ownership, environment file, and resource limits for the actual host before enabling it. Do not copy it over an existing unit with the same name.

## Resource limits

Starting budget: `MemoryMax=512M`, `CPUQuota=50%`, `TasksMax=64`. Confirm headroom alongside the existing application before enabling limits or service startup. Resource limits should be tuned from measurements, not assumed safe solely from these defaults.
