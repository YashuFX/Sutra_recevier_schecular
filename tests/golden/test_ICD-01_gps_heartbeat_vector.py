"""ICD-01: GPS_HEARTBEAT vector. Golden source: GT_ICD.md (ICD-01).

seq 7, timestamp T0 = 1793873100000000, body gps_utc T0, pps_locked 1, offset_ns -250 encode to
the 35 bytes of the vector (18 B header, 13 B body, 4 B CRC32), and the vector decodes back.
The hex is copied exactly from GT_ICD.md.
"""

from __future__ import annotations

import zlib

import pytest
from tests.fixtures.icd import ICD_01_HEX, T0_US, icd_01_datagram

from srs.domain.icd.codec import compute_crc, decode_datagram, encode_datagram
from srs.domain.icd.messages import GpsHeartbeat

pytestmark = pytest.mark.gate("ICD-01")

CRC_CHECK_INPUT = b"123456789"
CRC_CHECK_VALUE = 3_421_780_262  # 0xCBF43926, GT_ICD


def test_icd_01_the_heartbeat_encodes_to_the_vector() -> None:
    raw = encode_datagram(icd_01_datagram())
    assert raw.hex() == ICD_01_HEX
    assert len(raw) == 35


def test_icd_01_the_vector_decodes_to_the_heartbeat() -> None:
    datagram = decode_datagram(bytes.fromhex(ICD_01_HEX))
    assert datagram.seq == 7
    assert datagram.timestamp_us == T0_US
    assert datagram.message == GpsHeartbeat(gps_utc_us=T0_US, pps_locked=1, offset_ns=-250)


def test_icd_01_the_crc_is_zlib_crc32_over_header_and_payload() -> None:
    assert compute_crc(CRC_CHECK_INPUT) == CRC_CHECK_VALUE == zlib.crc32(CRC_CHECK_INPUT)
    raw = bytes.fromhex(ICD_01_HEX)
    assert int.from_bytes(raw[-4:], "big") == zlib.crc32(raw[:-4])
