"""ICD-04: reject order. Golden source: GT_ICD.md (ICD-04).

ICD-02 with each of its 688 bits flipped, one at a time. The decoder checks sync, version,
length, CRC and type in that order: a flip in sync gives `BadSync`, in version `BadVersion`, in
payload_len `LengthMismatch`, anywhere else `CrcError`. Never a decoded object.
"""

from __future__ import annotations

import pytest
from tests.fixtures.icd import ICD_02_HEX

from srs.domain.icd.codec import decode_datagram
from srs.domain.icd.errors import BadSync, BadVersion, CrcError, IcdError, LengthMismatch

pytestmark = pytest.mark.gate("ICD-04")

VECTOR = bytes.fromhex(ICD_02_HEX)
N_BITS = 688  # 86 bytes
SYNC_BITS = range(0, 16)
VERSION_BITS = range(16, 24)
PAYLOAD_LEN_BITS = range(128, 144)  # header bytes 16..17


def _flipped(bit: int) -> bytes:
    raw = bytearray(VECTOR)
    raw[bit // 8] ^= 0x80 >> (bit % 8)
    return bytes(raw)


def _expected(bit: int) -> type[IcdError]:
    if bit in SYNC_BITS:
        return BadSync
    if bit in VERSION_BITS:
        return BadVersion
    if bit in PAYLOAD_LEN_BITS:
        return LengthMismatch
    return CrcError


def test_icd_04_the_vector_has_688_bits_and_decodes_unflipped() -> None:
    assert len(VECTOR) * 8 == N_BITS
    decode_datagram(VECTOR)


@pytest.mark.parametrize("bit", range(N_BITS))
def test_icd_04_each_flipped_bit_gives_its_reject_reason(bit: int) -> None:
    expected = _expected(bit)
    with pytest.raises(expected) as caught:
        decode_datagram(_flipped(bit))
    assert type(caught.value) is expected  # exactly this reason, not a sibling


def test_icd_04_the_reasons_by_region_add_up() -> None:
    counts: dict[type[IcdError], int] = {}
    for bit in range(N_BITS):
        reason = _expected(bit)
        counts[reason] = counts.get(reason, 0) + 1
    assert counts == {BadSync: 16, BadVersion: 8, LengthMismatch: 16, CrcError: 648}
