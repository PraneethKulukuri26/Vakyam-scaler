"""Structured logging setup with request correlation and sensitive-data redaction."""

import logging
import re
import sys
from contextvars import ContextVar

request_id_ctx: ContextVar[str] = ContextVar("request_id", default="-")

_SECRET_PATTERN = re.compile(
    r"(?i)(api[_-]?key|api[_-]?subscription[_-]?key|authorization|bearer|token|secret|password)"
    r"(\s*[=:]\s*)([^\s,;]+)"
)


class RequestContextFilter(logging.Filter):
    """Attach the active correlation request_id to every log record."""

    def filter(self, record: logging.LogRecord) -> bool:
        record.request_id = request_id_ctx.get()
        return True


class SensitiveDataFilter(logging.Filter):
    """Redact credential-like key/value pairs from formatted log records."""

    def filter(self, record: logging.LogRecord) -> bool:
        message = record.getMessage()
        sanitized = _SECRET_PATTERN.sub(r"\1\2[REDACTED]", message)
        if sanitized != message:
            record.msg = sanitized
            record.args = ()
        return True


def configure_logging(log_level: str = "INFO") -> None:
    """Initialize consistent application-wide logging."""
    numeric_level = getattr(logging, log_level.upper(), logging.INFO)
    root_logger = logging.getLogger()
    root_logger.setLevel(numeric_level)

    formatter = logging.Formatter(
        fmt="%(asctime)s | %(levelname)-8s | %(name)s | req=%(request_id)s | %(message)s",
        datefmt="%Y-%m-%dT%H:%M:%S%z",
    )

    handler = logging.StreamHandler(sys.stdout)
    handler.setLevel(numeric_level)
    handler.setFormatter(formatter)
    handler.addFilter(RequestContextFilter())
    handler.addFilter(SensitiveDataFilter())

    root_logger.handlers.clear()
    root_logger.addHandler(handler)
