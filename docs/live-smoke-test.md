# Live Telegram smoke test (Phase 2)

This is a **local, isolated acceptance test** for the Phase 2 draft and publishing workflow. It is not a production deployment guide.

## Safety rules

- Use a separate test bot created with Telegram's official `@BotFather`.
- Use a new private test channel (and optionally a test group). Do not test against a real public channel.
- Run the bot on your own computer, not on a shared/production server.
- Never send the bot token, your `.env`, database, or backup to anyone or commit them to Git.
- Keep `WEB_ENABLED=false`; polling requires no public domain, webhook, inbound port, or reverse-proxy change.
- Stop the local bot with `Ctrl+C` when testing is finished.

## 1. Create a test bot and collect the owner ID

1. In Telegram, open `@BotFather`, send `/newbot`, and follow its instructions.
2. Copy the token into your local `.env` file only. Do not paste it into chat, an issue, or a pull request.
3. Obtain your numeric Telegram user ID. It is an identifier, not your bot token; set it as `OWNER_TELEGRAM_ID`.

## 2. Prepare a local Windows environment

Open PowerShell in a folder where you want the test project:

```powershell
git clone --branch phase-2/message-studio --single-branch https://github.com/SherlookHolmz/Glassi-bot.git
cd Glassi-bot
py -3.11 --version
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -e ".[dev,web]"
Copy-Item .env.example .env
notepad .env
```

In the local `.env`, set at least:

```dotenv
APP_ENV=development
LOG_LEVEL=INFO
TELEGRAM_BOT_TOKEN=PUT_YOUR_TEST_BOT_TOKEN_HERE
OWNER_TELEGRAM_ID=PUT_YOUR_NUMERIC_TELEGRAM_USER_ID_HERE
DATABASE_URL=sqlite+aiosqlite:///./data/glassi.db
WEB_ENABLED=false
```

Keep the other conservative defaults from `.env.example`. In development, `FERNET_KEY` is optional unless you enable a feature that uses encrypted secret storage.

## 3. Validate and start

Run these commands in the activated PowerShell environment:

```powershell
python -m app --check-config
alembic upgrade head
alembic current
python -m app
```

The config check should report `"status": "valid"`, `"bot_token_configured": true`, `"owner_id_configured": true`, and `"web_enabled": false`. The migration command should complete before the bot starts. Keep this terminal open while testing.

## 4. Test private-chat features

Open your test bot in Telegram and send `/start`.

- Confirm the welcome screen identifies you as the owner.
- Send `/studio` and create a new empty draft.
- Set a title and a short text, for example `<b>Glassi test</b>`.
- Add a URL button using the studio's displayed input format.
- Add one photo, then open preview and confirm it appears in your private chat.
- Save the draft as a personal template, open the template list, and apply it to another test draft.
- Return to the draft editor and confirm the buttons and media are shown.

Do not use a real audience or publish private test content to a public destination.

## 5. Test one private channel

1. Create a new private Telegram channel named, for example, `Glassi QA — DO NOT SHARE`.
2. Add the test bot as an administrator and grant permission to post messages.
3. In the bot's private chat, send `/add_destination` and use the channel selector. If your Telegram client does not support the selector, use the numeric channel ID with `/add_destination CHAT_ID`.
4. Send `/destinations` and confirm the channel appears as active.
5. In the test draft, choose the destination, review the confirmation screen, and explicitly confirm publishing.
6. Check both the bot's result message and the actual post in the private test channel.
7. If testing albums, add 2–10 compatible media items sequentially. Telegram does not attach inline keyboards to media groups; test buttons separately on a text post.

If a destination check fails, verify that the bot is still an administrator and has posting permission. Do not repeatedly retry a result marked **unknown**; inspect the test channel first because the original send may have succeeded.

## 6. Stop and report

- Stop the bot with `Ctrl+C`.
- Keep the local `.env` and `data/glassi.db` private.
- Report the exact failing step and its error text, or send screenshots with tokens and personal data hidden.
- Do not upload `.env`, database files, or raw logs containing secrets.

## Acceptance checklist

- [ ] Config check reports valid and token/owner configured.
- [ ] Alembic reaches the latest migration.
- [ ] Owner can open the bot and create/edit a draft.
- [ ] Preview works in the private chat.
- [ ] Personal template save/list/apply works.
- [ ] Test channel registers as active.
- [ ] A confirmed test post appears in the private channel.
- [ ] Bot stops cleanly with Ctrl+C.

A successful smoke test is necessary before considering a real deployment. It does not replace a backup, deployment review, or a separate security review.
