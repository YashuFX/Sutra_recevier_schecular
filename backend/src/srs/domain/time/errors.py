"""Typed errors of the time rules. `T0Invalid.reason` is the stable code for the 422 (P07)."""

from __future__ import annotations

from enum import StrEnum

from srs.domain.errors import DomainError, InvariantError


class T0Reason(StrEnum):
    """Why a T0 request is refused. The values are the API error codes (ARCHITECTURE section 3)."""

    NOT_ON_GRID = "T0_NOT_ON_GRID"
    TOO_SOON = "T0_TOO_SOON"
    FRAME_US_INVALID = "T0_FRAME_US_INVALID"
    # ASSUMPTION (P01 S1): a UTC request needs its time; the API maps this to 422 too.
    UTC_MISSING = "T0_UTC_MISSING"


class T0Invalid(DomainError):  # noqa: N818 -- the name is fixed by GT C-02 and the phase file
    """No T0 can be chosen from this request (API 422)."""

    def __init__(self, reason: T0Reason, message: str) -> None:
        super().__init__(f"{reason.value}: {message}")
        self.reason = reason


class TimeConfigError(InvariantError):
    """A time setting (`frame_us`, `lead_frames`, `arm_lead_us`) breaks its invariant."""
