# Architecture baseline

## Runtime shape

The first release is a single-owner, self-hosted installation. The bot, optional FastAPI health/API application, and their async services share one Python process and one asyncio event loop. Polling is the implemented Telegram transport in the current core engine. A webhook transport must be added as a mutually exclusive runtime mode, never alongside polling for the same bot token.

## Boundaries

- `app/bot`: aiogram dispatcher, Persian handlers/keyboards, authorization middleware, membership updates, and FSM adapter.
- `app/core`: cross-cutting security, logging, and error primitives.
- `app/db`: SQLAlchemy metadata, Owner/Admin accounts, destinations, sessions, and persistence.
- `app/services`: Owner/Admin and destination services are implemented; message, publishing, media, and scheduling services follow in later phases.
- `app/api`: optional HTTP endpoints. The default health API is loopback-only and disabled unless configured.
- `alembic`: database schema history.
- `scripts`: explicit operator tools; no automatic server mutation.

## Persistence

SQLite + aiosqlite is the baseline. WAL, foreign keys, busy timeout, conservative synchronous mode, and bounded auto-checkpoint are configured on connections. PostgreSQL is supported through `postgresql+asyncpg` for installations that need it. File-backed SQLite uses a one-connection pool with no overflow; PostgreSQL is capped at two pooled connections with no overflow. Migrations are explicit (`alembic upgrade head`); application startup does not create or alter schema.

Owner bootstrap uses the numeric `OWNER_TELEGRAM_ID` from the installation environment. Existing owner drift is rejected rather than silently transferring control. Admin grants/revocations are performed by the owner and revocation is a soft deactivation. Bot interactions are restricted to private chat and active database-backed accounts. Destination registration requires a Telegram chat lookup and a fresh bot-admin permission check; channels additionally require `can_post_messages`. The `my_chat_member` update synchronizes active state for already-registered destinations. Re-enabling a disabled destination requires a fresh Bot API check of membership and posting rights. The dispatcher-level error handler logs unexpected exceptions and returns a generic user-facing message without exposing exception details.

The FSM key hash is calculated from the complete aiogram `StorageKey` (bot, chat, user, thread, business connection, destiny, and guest marker). JSON payloads are size-limited and validated before persistence. A weakly retained per-key event-isolation lock serializes simultaneous updates for the same key inside the single process without keeping an unbounded lock dictionary; it is not a distributed lock and must be revisited before multi-process deployment.

## External integrations

MirzaBot and PasarGuard are separate systems, not source repositories for this product. Their adapters are out of scope for the current core engine. Mirza prize delivery remains manual until a real supported wallet API is proven. PasarGuard integration must use its documented REST API and a least-privilege key only after the installed version is verified.

## Host budget

Initial Docker/systemd planning budget: 512 MiB RAM, 0.5 CPU, 64 PIDs. Application defaults cap concurrent updates at 4 and each persisted FSM payload at 64 KiB. These are guardrails, not a substitute for measuring the process alongside existing services. No installer may claim ports 80/443 or change Caddy, Nginx, Apache, systemd services, or firewall rules automatically.

## Product/API constraints

Do not promise a full channel member list, arbitrary post view counts, definitive multi-account detection, account age, or actual Telegram message-bubble background coloring. Any later analytics must distinguish direct Bot API facts, proxy-link tracking, and estimates.
