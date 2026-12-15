"""Typed domain errors (RULES R3.6); the API layer maps each one to a problem+json code.

Pattern ported from DATS_Samay_Scheduler/backend/src/dats_samay/domain/errors.py (RULES R1.6),
cut down to the two bases P01 needs. Errors of one area live next to that area (for example
`domain/time/errors.py`), so this module never becomes a grab bag (RULES R3.3).
"""

from __future__ import annotations


class DomainError(ValueError):
    """Base of every error the domain raises on purpose."""


class InvariantError(DomainError):
    """A value was built or called with data that breaks a stated invariant."""

    def __init__(self, field: str, message: str) -> None:
        super().__init__(f"{field}: {message}")
        self.field = field
