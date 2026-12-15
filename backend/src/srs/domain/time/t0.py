"""T0 selection at Start: NOW, NEXT_MINUTE or a requested UTC time (ARCHITECTURE section 3).

T0 is on the grid of whole `frame_us` multiples since the UTC epoch; because `frame_us` divides
a minute, that is also a whole number of frames from every minute. The earliest allowed T0 is
`now + arm_lead_us` and the bound is inclusive (P00 PHASE-CHECK N1).
"""

from __future__ import annotations

from enum import StrEnum

from srs.domain.time.errors import T0Invalid, T0Reason, TimeConfigError
from srs.domain.time.grid import frame_us_is_valid
from srs.domain.time.units import US_PER_MINUTE


class T0Mode(StrEnum):
    """How the operator asks for T0."""

    NOW = "NOW"
    NEXT_MINUTE = "NEXT_MINUTE"
    UTC = "UTC"


def _ceil_to_multiple(value_us: int, step_us: int) -> int:
    """The smallest multiple of `step_us` that is >= `value_us` (exact, floor division)."""
    return -(-value_us // step_us) * step_us


def _requested_utc(requested_utc_us: int | None, earliest_us: int, frame_us: int) -> int:
    """Check a requested UTC time: on the grid first, then not before `earliest_us`."""
    if requested_utc_us is None:
        raise T0Invalid(T0Reason.UTC_MISSING, "mode UTC needs requested_utc_us")
    if requested_utc_us % frame_us != 0:
        raise T0Invalid(
            T0Reason.NOT_ON_GRID, f"{requested_utc_us} is not a multiple of {frame_us} us"
        )
    if requested_utc_us < earliest_us:
        raise T0Invalid(
            T0Reason.TOO_SOON, f"{requested_utc_us} is before now + arm_lead = {earliest_us}"
        )
    return requested_utc_us


def choose_t0(
    mode: T0Mode,
    now_us: int,
    arm_lead_us: int,
    frame_us: int,
    requested_utc_us: int | None = None,
) -> int:
    """T0 in int64 us UTC. `requested_utc_us` is read in UTC mode only.

    Raises T0Invalid (FRAME_US_INVALID, NOT_ON_GRID, TOO_SOON, UTC_MISSING) or
    TimeConfigError for a negative `arm_lead_us`.
    """
    if not frame_us_is_valid(frame_us):
        raise T0Invalid(
            T0Reason.FRAME_US_INVALID, f"frame_us {frame_us} must be positive and divide a minute"
        )
    if arm_lead_us < 0:
        raise TimeConfigError("arm_lead_us", f"must be >= 0, got {arm_lead_us}")
    earliest_us = now_us + arm_lead_us
    if mode is T0Mode.UTC:
        return _requested_utc(requested_utc_us, earliest_us, frame_us)
    step_us = US_PER_MINUTE if mode is T0Mode.NEXT_MINUTE else frame_us
    return _ceil_to_multiple(earliest_us, step_us)
