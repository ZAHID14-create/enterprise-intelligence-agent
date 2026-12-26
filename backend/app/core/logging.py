"""Structured logging with automatic secret/API-key redaction."""

from __future__ import annotations

import logging
import re
from typing import Iterable

_SECRET_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"(AIza[0-9A-Za-z\-_]{20,})"),
    re.compile(r"(sk-[0-9A-Za-z\-_]{16,})"),
    re.compile(r"(tvly-[0-9A-Za-z\-_]{16,})"),
    re.compile(r"(Bearer\s+)[0-9A-Za-z\.\-_]+", re.IGNORECASE),
    re.compile(r"((?:api[_-]?key|token|secret|password)\s*[=:]\s*)['\"]?([^\s'\",;]+)", re.IGNORECASE),
)


class SecretRedactionFilter(logging.Filter):
    """Redacts known credential formats and configured secret values from log messages."""

    def __init__(self, extra_secrets: Iterable[str] | None = None) -> None:
        super().__init__()
        self._extra_secrets = [s for s in (extra_secrets or []) if s and len(s) >= 8]

    def _redact(self, text: str) -> str:
        result = text
        for secret in self._extra_secrets:
            result = result.replace(secret, "[REDACTED]")
        for pattern in _SECRET_PATTERNS:
            if pattern.groups == 2:
                result = pattern.sub(r"\1[REDACTED]", result)
            else:
                result = pattern.sub("[REDACTED]", result)
        return result

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            record.msg = self._redact(record.msg)
        if record.args:
            if isinstance(record.args, tuple):
                record.args = tuple(
                    self._redact(a) if isinstance(a, str) else a for a in record.args
                )
            elif isinstance(record.args, dict):
                record.args = {
                    k: self._redact(v) if isinstance(v, str) else v
                    for k, v in record.args.items()
                }
        return True


def configure_logging(level: str = "INFO", extra_secrets: Iterable[str] | None = None) -> None:
    """Configure root application logging safely."""
    numeric_level = getattr(logging, level.upper(), logging.INFO)
    handler = logging.StreamHandler()
    handler.setFormatter(
        logging.Formatter(
            fmt="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )
    )
    handler.addFilter(SecretRedactionFilter(extra_secrets))

    root = logging.getLogger()
    root.setLevel(numeric_level)
    root.handlers.clear()
    root.addHandler(handler)

    # Quiet noisy third-party loggers
    for noisy in ("chromadb.telemetry", "httpx", "urllib3"):
        logging.getLogger(noisy).setLevel(logging.WARNING)
