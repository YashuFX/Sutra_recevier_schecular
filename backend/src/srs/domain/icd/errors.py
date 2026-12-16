"""Typed errors of the ICD v3 area (RULES R3.6).

S1 holds only the field-range error the FRAME_PLAN body packer needs; the codec's reject
reasons (`BadSync`, `CrcError`, ...) arrive with the codec (P05 S2).
"""

from __future__ import annotations

from srs.domain.errors import DomainError


class IcdFieldOutOfRange(DomainError):  # noqa: N818 -- the name states the condition
    """A message field does not fit its wire type (GT_ICD): never a silent truncation or wrap."""

    def __init__(self, field: str, value: int, low: int, high: int) -> None:
        super().__init__(f"{field}: {value} is outside {low}..{high}")
        self.field = field
        self.value = value
        self.low = low
        self.high = high
