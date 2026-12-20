"""Operational logging configured to avoid leaking sensitive medical content or API keys."""

import logging
import re

_REDACT_PATTERNS = [
    re.compile(r"(AIza[0-9A-Za-z\-_]{20,})"),
    re.compile(r"(Bearer\s+[0-9A-Za-z\-_\.]+)", re.IGNORECASE),
]


class PrivacyRedactingFilter(logging.Filter):
    """Redact credentials or authorization tokens if accidentally interpolated in logs."""

    def filter(self, record: logging.LogRecord) -> bool:
        message = str(record.getMessage())
        for pattern in _REDACT_PATTERNS:
            message = pattern.sub("[REDACTED]", message)
        record.msg = message
        record.args = ()
        return True


def get_logger(name: str = "ai_medical") -> logging.Logger:
    """Return a clean application logger with privacy filtering enabled."""
    logger = logging.getLogger(name)
    if not logger.handlers:
        handler = logging.StreamHandler()
        formatter = logging.Formatter(
            "%(asctime)s | %(levelname)s | %(name)s | %(message)s"
        )
        handler.setFormatter(formatter)
        handler.addFilter(PrivacyRedactingFilter())
        logger.addHandler(handler)
        logger.setLevel(logging.INFO)
        logger.propagate = False
    return logger
