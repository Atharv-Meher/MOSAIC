"""Structured JSON logging and secret redaction (15-observability-and-runbooks.md)."""

from __future__ import annotations

import json
import logging
import re
from datetime import datetime, timezone
from typing import Any

SENSITIVE_KEYS = frozenset(
    {
        "api_key",
        "model_api_key",
        "token",
        "access_token",
        "secret",
        "secret_key",
        "password",
        "authorization",
        "api_token_secret",
        "langfuse_secret_key",
        "object_storage_secret_key",
    }
)

SECRET_VALUE_PATTERN = re.compile(
    r"(?i)(sk-[A-Za-z0-9]{12,}|AIza[0-9A-Za-z\-_]{20,}|bearer\s+[A-Za-z0-9._\-]{12,})"
)


def redact_secrets(obj: Any) -> Any:
    """Recursively redact sensitive keys and credential-like strings from payloads/logs."""
    if isinstance(obj, dict):
        cleaned: dict[str, Any] = {}
        for k, v in obj.items():
            if str(k).lower() in SENSITIVE_KEYS:
                cleaned[k] = "[REDACTED]"
            else:
                cleaned[k] = redact_secrets(v)
        return cleaned
    if isinstance(obj, list):
        return [redact_secrets(item) for item in obj]
    if isinstance(obj, str):
        return SECRET_VALUE_PATTERN.sub("[REDACTED_SECRET]", obj)
    return obj


class JsonLogFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "service": getattr(record, "service", "mosaic"),
            "logger": record.name,
            "message": redact_secrets(record.getMessage()),
        }
        for field_name in ("request_id", "trace_id", "run_id", "event_type", "error_code"):
            val = getattr(record, field_name, None)
            if val is not None:
                payload[field_name] = val
        return json.dumps(payload, default=str)


def get_logger(name: str, service: str = "mosaic") -> logging.Logger:
    logger = logging.getLogger(name)
    if not logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(JsonLogFormatter())
        logger.addHandler(handler)
        logger.setLevel(logging.INFO)
    return logger
