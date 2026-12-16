"""Typed errors of the ICD v3 area (RULES R3.6).

`IcdFieldOutOfRange` is a value that does not fit its wire type (the encoder and the decoder
both raise it). The reject reasons of the datagram decoder are `BadSync`, `BadVersion`,
`LengthMismatch`, `CrcError` and `UnknownType`, checked in that order (GT_ICD ICD-04), and
`FragmentError` is a missing, duplicate or inconsistent fragment (ICD-03). All share `IcdError`,
so a caller that only needs "this is not a valid datagram" catches one type.
"""

from __future__ import annotations

from srs.domain.errors import DomainError


class IcdError(DomainError):
    """Base of the ICD errors: the value or bytes are not a valid ICD v3 datagram."""


class IcdFieldOutOfRange(IcdError):  # noqa: N818 -- the name states the condition
    """A message field does not fit its wire type (GT_ICD): never a silent truncation or wrap."""

    def __init__(self, field: str, value: int, low: int, high: int) -> None:
        super().__init__(f"{field}: {value} is outside {low}..{high}")
        self.field = field
        self.value = value
        self.low = low
        self.high = high


class BadSync(IcdError):  # noqa: N818 -- the name is the reject reason of GT_ICD ICD-04
    """The first two bytes are not the sync word 0xA55A."""


class BadVersion(IcdError):  # noqa: N818 -- reject reason (ICD-04)
    """The version byte is not 3."""


class LengthMismatch(IcdError):  # noqa: N818 -- reject reason (ICD-04, ICD-05)
    """`payload_len` disagrees with the datagram, or a body disagrees with its own counts."""


class CrcError(IcdError):
    """The CRC32 over header and payload does not match the trailer."""


class UnknownType(IcdError):  # noqa: N818 -- reject reason (ICD-05)
    """The type byte is not one of the seven ICD v3 message types (checked after the CRC)."""


class FragmentError(IcdError):
    """A FRAME_PLAN fragment set has a gap, a duplicate, or fragments of different plans."""
