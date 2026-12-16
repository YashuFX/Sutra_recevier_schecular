"""The datagram framing: header layout, CRC, reject order and encoder refusals (P05 S2, T2).

The goldens ICD-01..ICD-05 pin the vectors and the single-bit flips; this file adds the layout,
the precedence between two simultaneous faults and the encoder's own range errors.
"""

from __future__ import annotations

import struct

import pytest
from tests.fixtures.icd import ICD_01_HEX, ICD_02_HEX, T0_US, icd_01_datagram, icd_02_body

from srs.domain.icd.codec import (
    HEADER,
    HEADER_SIZE,
    OVERHEAD,
    SYNC,
    TRAILER_SIZE,
    VERSION,
    MsgType,
    build_frame,
    compute_crc,
    decode_datagram,
    encode_datagram,
    parse_frame,
)
from srs.domain.icd.errors import (
    BadSync,
    BadVersion,
    CrcError,
    IcdError,
    IcdFieldOutOfRange,
    LengthMismatch,
    UnknownType,
)
from srs.domain.icd.messages import Datagram, FramePlanFragment, GpsHeartbeat

ICD_01 = bytes.fromhex(ICD_01_HEX)


def test_the_sizes_and_constants_are_those_of_gt_icd() -> None:
    assert (HEADER_SIZE, TRAILER_SIZE, OVERHEAD) == (18, 4, 22)
    assert (SYNC, VERSION) == (0xA55A, 3)
    assert {t.name: t.value for t in MsgType} == {
        "OP_MODE": 0x04,
        "FRAME_ACK": 0x08,
        "DETECTION": 0x0A,
        "GPS_HEARTBEAT": 0x10,
        "FRAME_PLAN": 0x11,
        "LOOK_CANCEL": 0x12,
        "LOOK_EXECUTED": 0x13,
    }


def test_the_header_fields_sit_where_gt_icd_puts_them() -> None:
    sync, version, type_byte, seq, timestamp_us, payload_len = HEADER.unpack_from(ICD_01)
    assert (sync, version, type_byte, seq, timestamp_us, payload_len) == (
        0xA55A,
        3,
        0x10,
        7,
        T0_US,
        13,
    )


def test_the_crc_is_the_crc32_check_value() -> None:
    assert compute_crc(b"123456789") == 0xCBF43926


def test_parse_frame_returns_the_framing_fields_and_the_payload() -> None:
    type_byte, seq, timestamp_us, payload = parse_frame(ICD_01)
    assert (type_byte, seq, timestamp_us) == (0x10, 7, T0_US)
    assert payload == ICD_01[HEADER_SIZE:-TRAILER_SIZE]


def test_build_frame_round_trips_through_parse_frame() -> None:
    raw = build_frame(0x7F, 5, -6, b"abc")
    assert parse_frame(raw) == (0x7F, 5, -6, b"abc")
    assert len(raw) == OVERHEAD + 3


@pytest.mark.parametrize(
    ("raw", "reason"),
    [
        (b"", LengthMismatch),
        (b"\xa5", LengthMismatch),
        (b"\xff", BadSync),
        (b"\xa5\x5b", BadSync),
        (b"\xa5\x5a", LengthMismatch),
        (b"\xa5\x5a\x04", BadVersion),
        (b"\xa5\x5a\x03", LengthMismatch),
        (ICD_01[: OVERHEAD - 1], LengthMismatch),
    ],
)
def test_short_input_reports_the_first_cause_it_can_see(raw: bytes, reason: type[IcdError]) -> None:
    with pytest.raises(reason) as caught:
        decode_datagram(raw)
    assert type(caught.value) is reason


def _set(raw: bytes, offset: int, value: bytes) -> bytes:
    return raw[:offset] + value + raw[offset + len(value) :]


def test_two_faults_report_the_earlier_check() -> None:
    bad_version = _set(ICD_01, 2, b"\x09")
    bad_length = _set(ICD_01, 16, b"\x00\x02")
    bad_type = build_frame(0x7F, 1, 1, b"")
    corrupt_crc = bad_type[:-1] + bytes([bad_type[-1] ^ 1])
    cases = [
        (_set(bad_version, 0, b"\x00\x00"), BadSync),  # sync + version
        (_set(bad_length, 2, b"\x09"), BadVersion),  # version + length
        (_set(bad_length, 0, b"\x00\x00"), BadSync),  # sync + length
        (bad_length[:-1] + bytes([bad_length[-1] ^ 1]), LengthMismatch),  # length + crc
        (corrupt_crc, CrcError),  # crc + unknown type
        (bad_type, UnknownType),  # type alone
    ]
    for raw, reason in cases:
        with pytest.raises(reason) as caught:
            decode_datagram(raw)
        assert type(caught.value) is reason


def test_a_known_type_with_a_wrong_body_length_is_a_length_mismatch() -> None:
    raw = build_frame(MsgType.GPS_HEARTBEAT, 1, 1, b"\x00" * 12)  # layout is 13 B
    with pytest.raises(LengthMismatch):
        decode_datagram(raw)


def test_a_valid_crc_over_a_corrupt_body_is_still_refused() -> None:
    payload = bytes.fromhex(ICD_02_HEX)[HEADER_SIZE:-TRAILER_SIZE]
    raw = build_frame(MsgType.FRAME_PLAN, 1, 1, payload[:-4])  # one rx entry short
    with pytest.raises(LengthMismatch):
        decode_datagram(raw)


@pytest.mark.parametrize(
    ("type_byte", "seq", "timestamp_us", "field"),
    [
        (256, 0, 0, "type"),
        (0, -1, 0, "seq"),
        (0, 1 << 32, 0, "seq"),
        (0, 0, 1 << 63, "timestamp_us"),
        (0, 0, -(1 << 63) - 1, "timestamp_us"),
    ],
)
def test_the_frame_header_fields_are_range_checked(
    type_byte: int, seq: int, timestamp_us: int, field: str
) -> None:
    with pytest.raises(IcdFieldOutOfRange) as caught:
        build_frame(type_byte, seq, timestamp_us, b"")
    assert caught.value.field == field


def test_a_payload_over_65535_bytes_is_refused_not_truncated() -> None:
    with pytest.raises(IcdFieldOutOfRange) as caught:
        build_frame(0, 0, 0, b"\x00" * 65_536)
    assert caught.value.field == "payload_len"
    assert len(build_frame(0, 0, 0, b"\x00" * 65_535)) == 65_535 + OVERHEAD


def test_the_header_is_big_endian() -> None:
    raw = encode_datagram(Datagram(0x01020304, 0, GpsHeartbeat(0, 0, 0)))
    assert raw[4:8] == b"\x01\x02\x03\x04"
    assert struct.unpack_from(">I", raw, 4)[0] == 0x01020304


def test_decode_returns_the_header_fields_beside_the_message() -> None:
    datagram = decode_datagram(ICD_01)
    assert datagram == icd_01_datagram()


def test_a_plan_fragment_carries_its_index_in_the_body_header() -> None:
    raw = encode_datagram(Datagram(1, 2, FramePlanFragment(icd_02_body(), 1, 3)))
    payload = raw[HEADER_SIZE:-TRAILER_SIZE]
    assert payload[18:20] == b"\x01\x03"  # frag_idx, frag_cnt after n_looks, flags
    assert decode_datagram(raw).message == FramePlanFragment(icd_02_body(), 1, 3)
