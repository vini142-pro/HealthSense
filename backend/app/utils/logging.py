"""Structured JSON logger that prevents raw health text from entering logs."""

import json
import logging
from datetime import datetime, timezone
from typing import Any

SENSITIVE_KEYS = {
    "text",
    "symptom_text",
    "raw_text",
    "normalized_text",
    "user_input",
    "answer",
    "answers",
    "transcript",
    "comment",
    "message_text",
    "password",
    "password_hash",
    "otp",
    "otp_code",
    "blood_group",
    "allergies",
    "chronic_conditions",
    "current_medicines",
    "past_surgeries",
    "emergency_notes",
    "medical_profile",
}


def sanitize_log_fields(fields: dict[str, Any]) -> dict[str, Any]:
    """Redact any field that may contain raw user health text."""
    sanitized: dict[str, Any] = {}
    for key, value in fields.items():
        if key.lower() in SENSITIVE_KEYS:
            sanitized[key] = "[REDACTED_HEALTH_TEXT]"
        elif isinstance(value, dict):
            sanitized[key] = sanitize_log_fields(value)
        else:
            sanitized[key] = value
    return sanitized


class JsonFormatter(logging.Formatter):
    """Format log records as single-line JSON without raw health content."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "event": record.getMessage(),
        }
        extra_fields = getattr(record, "structured_fields", None)
        if isinstance(extra_fields, dict):
            payload.update(sanitize_log_fields(extra_fields))
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, default=str)


def get_logger(name: str, level: str = "INFO") -> logging.Logger:
    """Create or retrieve a structured JSON logger."""
    logger = logging.getLogger(name)
    if not logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(JsonFormatter())
        logger.addHandler(handler)
    logger.setLevel(getattr(logging, level.upper(), logging.INFO))
    logger.propagate = False
    return logger


def log_event(logger: logging.Logger, level: int, event: str, **fields: Any) -> None:
    """Emit a structured log event with automatic health-text redaction."""
    logger.log(level, event, extra={"structured_fields": sanitize_log_fields(fields)})
