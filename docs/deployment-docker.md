# Docker deployment (Bot-only)

The Compose file is intentionally Bot-only: it publishes no inbound port and does not touch host Caddy/Nginx/Apache. The optional HTTP server remains disabled.

1. Review the host's available resources and existing workloads.
2. Create `.env` from `.env.example`, set `TELEGRAM_BOT_TOKEN` and `FERNET_KEY`, and restrict its permissions.
3. Build the image and apply the database migration explicitly:

```bash
docker compose -f deploy/docker-compose.yml build
docker compose -f deploy/docker-compose.yml run --rm glassi-bot alembic upgrade head
docker compose -f deploy/docker-compose.yml run --rm glassi-bot python -m app --check-config
docker compose -f deploy/docker-compose.yml up -d
```

4. Inspect logs and container resource use. The initial limits are 512 MiB RAM, 0.5 CPU, and 64 PIDs; validate those against the host's other project before rollout.
5. Back up the database volume using a controlled maintenance/backup procedure and keep an off-host copy.

The container runs as UID/GID 10001, uses a read-only root filesystem, drops Linux capabilities, and writes persistent application data only to the named volume. Do not mount the repository's `.env` into the image or bake secrets into build arguments.
