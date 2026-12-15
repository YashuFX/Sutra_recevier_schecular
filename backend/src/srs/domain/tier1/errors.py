"""Typed errors of the Tier 1 area (RULES R3.6)."""

from __future__ import annotations

from srs.domain.errors import DomainError


class ConfigInvalid(DomainError):  # noqa: N818 -- the name is fixed by GT T1-02
    """A Tier 1 configuration value breaks a stated rule (GT T1-02); the API maps it to 422/500.

    Raised when a configuration object is built, never later, so a bad weight set cannot reach
    a scoring call.
    """

    def __init__(self, field: str, message: str) -> None:
        super().__init__(f"{field}: {message}")
        self.field = field
