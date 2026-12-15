"""The wall-clock port as the domain sees it.

`srs.core.clock.Clock` has the same two methods; `SystemClock` and `FakeClock` satisfy this
Protocol structurally. The domain may not import `srs.core` (contract a1-domain-pure), so the
two-method Protocol is declared here (ARCHITECTURE section 1: "Clock port" in `domain/time/`).
Pure functions take `now_us` as an argument; this port is for the code that must read it.
"""

from __future__ import annotations

from typing import Protocol


class Clock(Protocol):
    """Port for time; never `datetime.now` (RULES R3.7)."""

    def now_us(self) -> int:
        """Wall-clock UTC, microseconds since 1970-01-01T00:00:00Z."""
        ...

    def monotonic_ns(self) -> int:
        """Monotonic nanoseconds, for durations only (RULES R4.3)."""
        ...
