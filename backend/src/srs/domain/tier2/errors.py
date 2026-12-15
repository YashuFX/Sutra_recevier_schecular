"""Typed errors of the Tier 2 area (RULES R3.6)."""

from __future__ import annotations

from srs.domain.errors import DomainError


class Tier2ConfigInvalid(DomainError):  # noqa: N818 -- the name states the condition (T1-02 style)
    """A Tier 2 configuration value breaks a stated rule (DEC-026 / DEC-027, N-C1).

    Raised when the configuration is built or checked at start-up, never inside a frame.
    """

    def __init__(self, field: str, message: str) -> None:
        super().__init__(f"{field}: {message}")
        self.field = field


class PackInputInvalid(DomainError):  # noqa: N818 -- the name states the condition
    """`pack_frame` was given a demand or a carry-in it can never place (DEC-026 rule 7).

    The caller (the look builder, P05 / P07) must not build such a look: it is a bug or a
    configuration error, not a deferral.
    """

    def __init__(self, field: str, message: str) -> None:
        super().__init__(f"{field}: {message}")
        self.field = field


class PackInvariantError(DomainError):
    """A packing invariant of DEC-026 rule 5 broke: a defect in `pack_frame`, never an input."""
