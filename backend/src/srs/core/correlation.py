"""Request correlation id (`X-Request-ID`) carried in a context variable (RULES R6.8).

Ported from DATS_Samay_Scheduler/backend/src/dats_samay/core/correlation.py (RULES R1.6).

The API middleware sets it for the life of a request; the log processor reads it, so every log
line written while handling that request carries the same `corr_id`.
"""

from __future__ import annotations

import re
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar

REQUEST_ID_HEADER = "X-Request-ID"
NO_REQUEST = "-"  # corr_id of log lines written outside a request (start-up, shutdown)
# ASSUMPTION: ids are short printable tokens; anything else is replaced, never echoed, so a
# client cannot inject newlines or huge strings into logs and response headers.
MAX_REQUEST_ID_LENGTH = 128
_VALID_REQUEST_ID = re.compile(r"[A-Za-z0-9._:\-]+")

_corr_id: ContextVar[str] = ContextVar("corr_id", default=NO_REQUEST)


def current_corr_id() -> str:
    """The correlation id of the request being handled, or `-` outside a request."""
    return _corr_id.get()


def new_corr_id() -> str:
    """A fresh id for a request that sent none."""
    return str(uuid.uuid4())


def accept_or_generate(header_value: str | None) -> str:
    """Use the client's id when it is well formed, otherwise generate a uuid4."""
    if (
        header_value
        and len(header_value) <= MAX_REQUEST_ID_LENGTH
        and _VALID_REQUEST_ID.fullmatch(header_value)
    ):
        return header_value
    return new_corr_id()


@contextmanager
def correlation_scope(corr_id: str) -> Iterator[str]:
    """Bind `corr_id` for the duration of the block."""
    token = _corr_id.set(corr_id)
    try:
        yield corr_id
    finally:
        _corr_id.reset(token)
