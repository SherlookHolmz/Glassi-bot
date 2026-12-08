import json
import logging

from app.core.logging import JsonFormatter, SecretRedactionFilter, redact_sensitive


def test_redacts_telegram_token_and_key_assignments():
    message = "bad token=123456:ABCDEFGHIJKLMNOPQRSTUVWXYZabcdef api_key=sk-secret-value"
    redacted = redact_sensitive(message)
    assert "123456:" not in redacted
    assert "sk-secret-value" not in redacted
    assert "[REDACTED]" in redacted


def test_redacts_environment_secret_names_and_database_url_passwords():
    message = (
        "TELEGRAM_BOT_TOKEN=123456:ABCDEFGHIJKLMNOPQRSTUVWXYZabcdef "
        'FERNET_KEY="a-secret-fernet-key" '
        "DATABASE_URL=postgresql+asyncpg://glassi:db-password@db.internal:5432/glassi"
    )
    redacted = redact_sensitive(message)
    for secret in (
        "123456:",
        "a-secret-fernet-key",
        "db-password",
    ):
        assert secret not in redacted
    assert "TELEGRAM_BOT_TOKEN=[REDACTED]" in redacted
    assert 'FERNET_KEY="[REDACTED]"' in redacted
    assert "glassi:[REDACTED]@db.internal" in redacted


def test_json_formatter_emits_valid_structured_record():
    record = logging.LogRecord("glassi.test", logging.INFO, __file__, 10, "hello", (), None)
    payload = json.loads(JsonFormatter().format(record))
    assert payload["level"] == "INFO"
    assert payload["logger"] == "glassi.test"
    assert payload["message"] == "hello"


def test_filter_removes_secret_from_formatted_message():
    record = logging.LogRecord(
        "glassi.test",
        logging.INFO,
        __file__,
        10,
        "token=%s",
        ("123456:ABCDEFGHIJKLMNOPQRSTUVWXYZabcdef",),
        None,
    )
    assert SecretRedactionFilter().filter(record)
    assert "123456:" not in record.getMessage()


def test_redacts_bearer_authorization_tokens():
    redacted = redact_sensitive("Authorization: Bearer eyJhbGciOiJIUzI1NiJ9.payload.signature")
    assert "payload.signature" not in redacted
    assert "Bearer [REDACTED]" in redacted


def test_filter_redacts_exception_text_and_handles_bad_format_string():
    record = logging.LogRecord(
        "glassi.test",
        logging.ERROR,
        __file__,
        10,
        "token=%s",
        ("one", "extra"),
        None,
    )
    record.exc_text = "Authorization: Bearer very-secret-token"
    assert SecretRedactionFilter().filter(record)
    assert record.getMessage() == "[LOG_MESSAGE_REDACTED_DUE_TO_FORMATTING_ERROR]"
    assert "very-secret-token" not in record.exc_text


def test_json_formatter_handles_bad_format_arguments_without_leaking_them():
    record = logging.LogRecord(
        "glassi.test",
        logging.ERROR,
        __file__,
        10,
        "token=%s",
        ("safe", "unexpected"),
        None,
    )
    payload = json.loads(JsonFormatter().format(record))
    assert payload["message"] == "[LOG_MESSAGE_REDACTED_DUE_TO_FORMATTING_ERROR]"
    assert "unexpected" not in json.dumps(payload)


def test_json_formatter_redacts_exception_traceback():
    try:
        raise RuntimeError("api_key=private-provider-key")
    except RuntimeError:
        import sys

        record = logging.LogRecord(
            "glassi.test", logging.ERROR, __file__, 10, "request failed", (), sys.exc_info()
        )

    payload = json.loads(JsonFormatter().format(record))
    assert payload["message"] == "request failed"
    assert "private-provider-key" not in payload["exception"]


def test_configure_logging_installs_json_handler(monkeypatch):
    import app.core.logging as logging_module

    root = logging.getLogger()
    original_handlers = root.handlers[:]
    original_level = root.level
    try:
        logging_module.configure_logging("DEBUG")
        assert len(root.handlers) == 1
        assert isinstance(root.handlers[0].formatter, JsonFormatter)
        assert any(isinstance(item, SecretRedactionFilter) for item in root.handlers[0].filters)
        assert root.level == logging.DEBUG
        assert logging.getLogger("httpx").level == logging.INFO
    finally:
        root.handlers = original_handlers
        root.setLevel(original_level)
