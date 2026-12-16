"""Wire-type limits and the one range check shared by every ICD v3 packer and unpacker.

New code (GT_ICD). The integer limits of the unsigned and signed widths, the angle ranges in
whole millidegrees and `check`, which raises `IcdFieldOutOfRange` (never a silent wrap or
truncation). Encoders and decoders call the same `check`, so a value that cannot be encoded can
never be decoded either (ICD-06: `encode(decode(b)) == b`).

ASSUMPTION: azimuth is 0..359 999 mdeg (360 000 is the same direction as 0 and the compiler wraps
it, P05 D13); elevation is -90 000..90 000 mdeg.
"""

from __future__ import annotations

from srs.domain.icd.errors import IcdFieldOutOfRange

U8_MAX = 0xFF
U16_MAX = 0xFFFF
U32_MAX = 0xFFFF_FFFF
I16_MIN, I16_MAX = -(1 << 15), (1 << 15) - 1
I32_MIN, I32_MAX = -(1 << 31), (1 << 31) - 1
I64_MIN, I64_MAX = -(1 << 63), (1 << 63) - 1
AZ_MAX_MDEG = 359_999  # 0 .. 359.999 deg
EL_LIMIT_MDEG = 90_000  # -90 .. 90 deg


def check(field: str, value: int, low: int, high: int) -> int:
    """`value` if it lies in `low..high`, else `IcdFieldOutOfRange` naming the field."""
    if not low <= value <= high:
        raise IcdFieldOutOfRange(field, value, low, high)
    return value
