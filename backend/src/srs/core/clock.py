"""The only module allowed to read the wall clock (RULES R3.7, R4.3).

Ported from DATS_Samay_Scheduler/backend/src/dats_samay/core/clock.py (RULES R1.6).
Everything else receives a `Clock`. Time is int64 microseconds since the Unix epoch, UTC
(DEC-003, RULES R4.2); durations come from the monotonic reading, never from wall-clock
differences.
"""

from __future__ import annotations

import time
from datetime import UTC, datetime, timedelta
from typing import Protocol

_EPOCH_UTC = datetime(1970, 1, 1, tzinfo=UTC)
_NS_PER_US = 1_000


class Clock(Protocol):
    """Port for time. Domain and use-case code depend on this, never on `datetime.now`."""

    def now_us(self) -> int:
        """Wall-clock UTC, microseconds since 1970-01-01T00:00:00Z."""
        ...

    def monotonic_ns(self) -> int:
        """Monotonic nanoseconds, for durations only."""
        ...


def utc_from_us(timestamp_us: int) -> datetime:
    """The aware UTC datetime for an int64 microsecond timestamp (exact, no float)."""
    return _EPOCH_UTC + timedelta(microseconds=timestamp_us)


def us_from_utc(moment: datetime) -> int:
    """Exact int64 microseconds of an aware datetime (no float); a naive one is refused."""
    if moment.tzinfo is None:
        raise ValueError("a naive datetime has no instant (RULES R4.1)")
    return (moment - _EPOCH_UTC) // timedelta(microseconds=1)


class SystemClock:
    """The real clock."""

    def now_us(self) -> int:
        return time.time_ns() // _NS_PER_US

    def monotonic_ns(self) -> int:
        return time.monotonic_ns()


class FakeClock:
    """A clock that only moves when the test says so (deterministic tests, RULES R5.4)."""

    def __init__(self, start_us: int = 0, monotonic_start_ns: int = 0) -> None:
        self._now_us = start_us
        self._monotonic_ns = monotonic_start_ns

    def now_us(self) -> int:
        return self._now_us

    def monotonic_ns(self) -> int:
        return self._monotonic_ns

    def advance_us(self, delta_us: int) -> None:
        """Move both readings forward by `delta_us` microseconds."""
        if delta_us < 0:
            raise ValueError("a FakeClock never moves backwards")
        self._now_us += delta_us
        self._monotonic_ns += delta_us * _NS_PER_US
