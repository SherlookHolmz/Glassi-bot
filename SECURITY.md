# Security policy

## Reporting

Please do not publish exploitable vulnerabilities, tokens, private messages, or personal data in public issues. Contact the repository owner privately through GitHub's available security reporting channel.

## Secret handling

- Never commit `.env`, Telegram bot tokens, Fernet keys, provider API keys, private certificates, databases, or backups.
- If a token is exposed, revoke/rotate it with its issuer immediately; removing it from the latest commit is not sufficient.
- Do not log request authorization headers or full secret-bearing settings objects.
- Use least-privilege credentials for any future external provider adapter.

## Deployment

Run as an unprivileged dedicated user, keep writable paths narrow, bind optional HTTP endpoints to loopback unless a reviewed proxy design requires otherwise, and back up data before migrations or restores.
