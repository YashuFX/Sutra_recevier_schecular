"""ICD-05: unknown type and length. Golden source: GT_ICD.md (ICD-05).

Type 0x7F gives `UnknownType`; a payload_len that is not the actual length gives `LengthMismatch`
(never a partial object). The unknown-type datagram carries a valid CRC (the type is checked after
the CRC); a corrupted type byte is a `CrcError` (ICD-04).
"""

from __future__ import annotations

import pytest
from tests.fixtures.icd import ICD_02_HEX

from srs.domain.icd.codec import HEADER_SIZE, build_frame, decode_datagram
from srs.domain.icd.errors import CrcError, LengthMismatch, UnknownType

pytestmark = pytest.mark.gate("ICD-05")

UNKNOWN_TYPE = 0x7F
VECTOR = bytes.fromhex(ICD_02_HEX)
PAYLOAD = VECTOR[HEADER_SIZE:-4]
PAYLOAD_LEN_AT = 16  # header byte offset of payload_len


def test_icd_05_unknown_type_with_a_valid_crc() -> None:
    raw = build_frame(UNKNOWN_TYPE, 1, 2, PAYLOAD)
    with pytest.raises(UnknownType):
        decode_datagram(raw)


def test_icd_05_the_same_type_byte_without_a_valid_crc_is_a_crc_error() -> None:
    raw = bytearray(VECTOR)
    raw[3] = UNKNOWN_TYPE  # the type byte of the real vector, CRC left as it was
    with pytest.raises(CrcError):
        decode_datagram(bytes(raw))


@pytest.mark.parametrize("delta", [-64, -1, 1, 1000])
def test_icd_05_payload_len_that_is_not_the_actual_length(delta: int) -> None:
    raw = bytearray(VECTOR)
    raw[PAYLOAD_LEN_AT : PAYLOAD_LEN_AT + 2] = (len(PAYLOAD) + delta).to_bytes(2, "big")
    with pytest.raises(LengthMismatch):
        decode_datagram(bytes(raw))


@pytest.mark.parametrize("cut", [1, 4, 22, 60])
def test_icd_05_a_truncated_datagram_is_a_length_mismatch(cut: int) -> None:
    with pytest.raises(LengthMismatch):
        decode_datagram(VECTOR[:-cut])


def test_icd_05_extra_trailing_bytes_are_a_length_mismatch() -> None:
    with pytest.raises(LengthMismatch):
        decode_datagram(VECTOR + b"\x00")
