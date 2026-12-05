from __future__ import annotations

import json
import logging
import re
import sys
from datetime import datetime, timezone
from typing import Any

_TELEGRAM_TOKEN = re.compile(r"\b\d{6,}:[A-Za-z0-9_-]{20,}\b")
_BEARER_TOKEN = re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._~+/-]+=*")
_AUTHORIZATION = re.compile(
    r"(?i)\b(authorization)(\s*[:=]\s*)(Bearer\s+)?([^\s,;]+)"
)
_SECRET_ASSIGNMENT = re.compile(
    r"(?i)\b(token|api[_-]?key|secret|password)\b(\s*[:=]\s*)([^\s,;]+)"
)


def redact_sensitive(value: str) -> str:
    value = _TELEGRAM_TOKEN.sub("[REDACTED_TELEGRAM_TOKEN]", value)
    value = _BEARER_TOKEN.sub("Bearer [REDACTED]", value)
    value = _AUTHORIZATION.sub(r"\1\2\3[REDACTED]", value)
    return _SECRET_ASSIGNMENT.sub(r"\1\2[REDACTED]", value)


class SecretRedactionFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        try:
            record.msg = redact_sensitive(record.getMessage())
            record.args = ()
        except Exception:
            record.msg = "[LOG_MESSAGE_REDACTED_DUE_TO_FORMATTING_ERROR]"
            record.args = ()
        if record.exc_text:
            record.exc_text = redact_sensitive(record.exc_text)
        return True


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": datetime.fromtimestamp(record.created, timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": redact_sensitive(record.getMessage()),
        }
        if record.exc_info:
            payload["exception"] = redact_sensitive(self.formatException(record.exc_info))
        return json.dumps(payload, ensure_ascii=False, separators=(",", ":"))


def configure_logging(level: str = "INFO") -> None:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())
    handler.addFilter(SecretRedactionFilter())

    root = logging.getLogger()
    root.handlers.clear()
    root.addHandler(handler)
    root.setLevel(level)

    for noisy_logger in ("aiogram.event", "httpx", "httpcore", "uvicorn.access"):
        logging.getLogger(noisy_logger).setLevel(max(logging.INFO, logging.getLevelName(level)))
