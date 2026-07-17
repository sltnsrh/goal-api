import json
import logging
import sys
import time
import uuid
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import UTC, datetime
from typing import Any

request_id_var: ContextVar[str | None] = ContextVar("request_id", default=None)

_APP_LOGGER_NAME = "app"


class RequestIdFilter(logging.Filter):
    """Injects request_id from ContextVar into every LogRecord."""

    def filter(self, record: logging.LogRecord) -> bool:
        record.request_id = request_id_var.get()
        return True


class JsonFormatter(logging.Formatter):
    """Renders each LogRecord as a single JSON line with a UTC timestamp."""

    _OPTIONAL_FIELDS = (
        "event",
        "method",
        "path",
        "status_code",
        "duration_ms",
        "operation",
        "model",
        "success",
        "error_type",
        "request_id",
    )

    def format(self, record: logging.LogRecord) -> str:
        log_dict: dict[str, Any] = {
            "timestamp": datetime.fromtimestamp(record.created, tz=UTC).isoformat(
                timespec="milliseconds"
            ),
            "level": record.levelname,
        }

        for field in self._OPTIONAL_FIELDS:
            if hasattr(record, field):
                log_dict[field] = getattr(record, field)

        return json.dumps(log_dict)


def new_request_id() -> str:
    """Generate a new unique request ID."""
    return uuid.uuid4().hex


def configure_logging(level: str) -> None:
    """Configure structured JSON logging on a dedicated "app" logger.

    Deliberately avoids touching the root logger: third-party libraries
    (httpx, sqlalchemy, uvicorn) log through their own loggers and must not
    leak into this JSON stream with unvalidated field content. Idempotent —
    safe to call more than once (e.g. module reload) without duplicating
    handlers.

    Args:
        level: Logging level as string (e.g., "INFO", "DEBUG").
    """
    app_logger = logging.getLogger(_APP_LOGGER_NAME)
    app_logger.handlers.clear()
    app_logger.propagate = False

    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())
    handler.addFilter(RequestIdFilter())

    app_logger.addHandler(handler)
    app_logger.setLevel(level.upper())

    # uvicorn.access would otherwise emit a duplicate plain-text line per request.
    logging.getLogger("uvicorn.access").disabled = True


@contextmanager
def log_ai_call(operation: str, model: str):
    """Context manager for logging AI API calls.

    Tracks duration, captures success/error, and logs one line per AI call.
    Never logs exception messages (which could contain sensitive prompts) —
    only the exception type name.

    Args:
        operation: Operation type ("analyze", "plan", or "review").
        model: The OpenAI model used for this call.

    Raises:
        Re-raises any caught exception after logging.
    """
    logger = logging.getLogger(__name__)
    start_time = time.perf_counter()
    success = False
    error_type = None

    try:
        yield
        success = True
    except Exception as exc:
        error_type = type(exc).__name__
        raise
    finally:
        duration_ms = (time.perf_counter() - start_time) * 1000
        logger.info(
            "ai_call",
            extra={
                "event": "ai_call",
                "operation": operation,
                "model": model,
                "duration_ms": round(duration_ms, 2),
                "success": success,
                "error_type": error_type,
            },
        )
