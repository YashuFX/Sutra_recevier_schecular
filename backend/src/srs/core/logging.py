"""Structured JSON logging on stdout (RULES R6.8).

Ported from DATS_Samay_Scheduler/backend/src/dats_samay/core/logging.py (RULES R1.6).

One JSON object per line with `ts` (UTC, ends in `Z`), `level`, `event`, `service`, `version`
and `corr_id`. Our own structlog events and the standard-library loggers (uvicorn, sqlalchemy,
alembic, celery) share one pipeline, so nothing reaches stdout in another format. Values under
keys that look like secrets are masked before rendering.
"""

from __future__ import annotations

import logging
import sys
from collections.abc import Mapping
from typing import Any

import structlog
from structlog.typing import EventDict, Processor, WrappedLogger

from srs.core.clock import Clock, utc_from_us
from srs.core.correlation import current_corr_id

REDACTED = "***"
_SECRET_KEY_PARTS = ("password", "passwd", "token", "secret", "authorization", "api_key")
# uvicorn's own loggers are re-routed into the shared pipeline; its access log is replaced by
# the `http.request` event of the correlation middleware, which carries the corr_id.
_UVICORN_LOGGERS = ("uvicorn", "uvicorn.error")
_SILENCED_LOGGERS = ("uvicorn.access",)


def _is_secret_key(key: str) -> bool:
    lowered = key.lower()
    return any(part in lowered for part in _SECRET_KEY_PARTS)


def redact(value: Any) -> Any:
    """Return `value` with the content of secret-looking keys masked, recursively."""
    if isinstance(value, Mapping):
        return {
            key: REDACTED if isinstance(key, str) and _is_secret_key(key) else redact(item)
            for key, item in value.items()
        }
    if isinstance(value, list | tuple):
        return [redact(item) for item in value]
    return value


def _redaction_processor(_: WrappedLogger, __: str, event_dict: EventDict) -> EventDict:
    masked: EventDict = redact(event_dict)
    return masked


def _context_processor(service: str, version: str, clock: Clock) -> Processor:
    """Add `ts`, `service`, `version` and `corr_id` to every record."""

    def add_context(_: WrappedLogger, __: str, event_dict: EventDict) -> EventDict:
        stamp = utc_from_us(clock.now_us()).isoformat(timespec="microseconds")
        event_dict["ts"] = stamp.removesuffix("+00:00") + "Z"
        event_dict["service"] = service
        event_dict["version"] = version
        event_dict["corr_id"] = current_corr_id()
        return event_dict

    return add_context


def _shared_processors(service: str, version: str, clock: Clock) -> list[Processor]:
    return [
        structlog.stdlib.add_log_level,
        _context_processor(service, version, clock),
        _redaction_processor,
        structlog.processors.format_exc_info,
    ]


def configure_logging(*, level: str, service: str, version: str, clock: Clock) -> None:
    """Route structlog and the standard library to JSON lines on stdout. Safe to call again."""
    shared = _shared_processors(service, version, clock)
    structlog.configure(
        processors=[*shared, structlog.stdlib.ProcessorFormatter.wrap_for_formatter],
        logger_factory=structlog.stdlib.LoggerFactory(),
        wrapper_class=structlog.stdlib.BoundLogger,
        cache_logger_on_first_use=False,
    )
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(
        structlog.stdlib.ProcessorFormatter(
            foreign_pre_chain=shared,
            processors=[
                structlog.stdlib.ProcessorFormatter.remove_processors_meta,
                structlog.processors.JSONRenderer(sort_keys=True),
            ],
        )
    )
    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(level)
    for name in _UVICORN_LOGGERS:
        uvicorn_logger = logging.getLogger(name)
        uvicorn_logger.handlers = []
        uvicorn_logger.propagate = True
    for name in _SILENCED_LOGGERS:
        silenced = logging.getLogger(name)
        silenced.handlers = []
        silenced.propagate = False


def get_logger(name: str) -> structlog.stdlib.BoundLogger:
    """A structlog logger; events are named `area.action_result` (BE3 section 1)."""
    logger: structlog.stdlib.BoundLogger = structlog.get_logger(name)
    return logger


__all__ = ["REDACTED", "configure_logging", "get_logger", "redact"]
