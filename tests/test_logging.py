import json
import logging

from app.core.logging import JsonFormatter, SecretRedactionFilter, redact_sensitive


def test_redacts_telegram_token_and_key_assignments():
    message = "bad token=123456:ABCDEFGHIJKLMNOPQRSTUVWXYZabcdef api_key=sk-secret-value"
    redacted = redact_sensitive(message)
    assert "123456:" not in redacted
    assert "sk-secret-value" not in redacted
    assert "[REDACTED]" in redacted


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
