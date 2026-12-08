# Message Studio (Phase 2)

## Access policy: drafts and personal templates

- All private bot interactions remain restricted to active Owner/Admin records in `user_accounts`.
- Owner has read, edit, archive, preview and publish access to all non-archived drafts and saved templates.
- Admin access is restricted to records where `created_by_user_id == actor.id`.
- Both ownership and `UserAccount.is_active` are re-verified in database queries (`_actor_clause`), not trusted solely from a cached `UserIdentity` snapshot. Deactivated accounts (both Owner and Admin) fail closed.
- Applying a personal template copies a validated snapshot into the draft; deleting the template does not alter existing drafts.

## Destination revalidation before publish

Before each destination send, `PublishingService` obtains the bot's own ID with `get_me`, then calls `get_chat` and `get_chat_member` with that bot ID. Channels require administrator/creator status and `can_post_messages=True`. Groups/supergroups require administrator/creator status and must not explicitly deny `can_send_messages`. Forum destinations require a supergroup, `is_forum=True`, and a positive thread ID.

Validation failures are recorded as failed attempts for that destination. Other destinations in the same batch remain independent. A Forum topic's exact existence cannot be checked by a read-only Bot API method; Telegram may reject the actual send if the topic no longer exists. No probe message is sent.

## Idempotency, concurrency and unknown outcomes

- Telegram send methods do not accept an idempotency key; exactly-once delivery across arbitrary crashes/timeouts cannot be guaranteed.
- Each explicit confirmation creates a durable `PublishBatch`; each `(batch_id, destination_id)` has one unique `PublishAttempt`.
- Replaying an existing `batch_key` checks batch ownership/parameters before validating current destination active flags and returns the persisted batch result (`replayed=True`) without re-sending.
- Attempt state is committed as `sending` before the Telegram send call.
- Definite API rejections are `failed`; successful responses are `sent`; ambiguous transport/process outcomes are `unknown` and are not retried automatically.
- On startup, before polling, `recover_interrupted_sends()` converts leftover `sending` to `unknown` and leftover `pending` to `failed`, then finalizes the batch. It must run once in the single-process runtime; do not run it concurrently from multiple active bot processes.
- An operator must inspect the destination before intentionally starting a new batch after `unknown`; duplicates remain possible where Telegram's outcome cannot be determined.

## Media, sequential album composition, and buttons

- Media items are added individually one message at a time. **Transactional `media_group_id` input buffering is out of scope for Phase 2**; forwarding multiple items at once processes each update sequentially rather than as an atomic group transaction.
- Outgoing media groups (`sendMediaGroup`) must contain 2–10 items. Documents cannot be mixed with photos/videos in one group.
- Outgoing album captions apply to the first item only; Telegram does not support inline keyboards on media groups.
- Bot API cannot change message bubble background color. Supported native button styles depend on Telegram/aiogram versions; emoji fallback is visual text, not a Telegram button background color.
- **`callback` buttons are disabled fail-closed in Phase 2** across input parsing, stored-JSON decoding, keyboard rendering, and UI guidance, because the private Owner/Admin router does not implement a recipient-facing public callback contract. Supported Phase 2 button types are `url`, `bot_link`, `channel_link`, and `webapp`.
- `webapp` buttons are available only in private chats between a user and the bot. They are valid for private preview but are rejected during publish preflight for channel/group destinations, before a publish batch is created.
- Message pinning is out of scope for Phase 2.
