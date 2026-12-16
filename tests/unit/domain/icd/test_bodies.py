"""The six fixed-layout bodies: layouts against GT_ICD, strict unpack, enum and range errors."""

from __future__ import annotations

from collections.abc import Callable

import pytest

from srs.domain.icd.bodies import (
    DETECTION,
    FRAME_ACK,
    GPS_HEARTBEAT,
    LOOK_EXECUTED,
    OP_MODE,
    pack_detection,
    pack_frame_ack,
    pack_gps_heartbeat,
    pack_look_cancel,
    pack_look_executed,
    pack_op_mode,
    unpack_detection,
    unpack_frame_ack,
    unpack_gps_heartbeat,
    unpack_look_cancel,
    unpack_look_executed,
    unpack_op_mode,
)
from srs.domain.icd.errors import IcdFieldOutOfRange, LengthMismatch
from srs.domain.icd.messages import (
    AckStatus,
    Detection,
    ExecStatus,
    FrameAck,
    GpsHeartbeat,
    LookCancel,
    LookExecuted,
    OpCmd,
    OpMode,
)

ACK = FrameAck(42, 7, 2, AckStatus.REJECT, 513)
EXECUTED = LookExecuted(1001, 7, 1_793_873_100_020_000, ExecStatus.SKIPPED, 9)
DETECT = Detection(1001, 3, 1_793_873_100_020_000, 102_266, -1_500, 865_000, -46_700, -125)
OP = OpMode(OpCmd.PAUSE, 42, 1_793_873_100_000_000)
HEARTBEAT = GpsHeartbeat(1_793_873_100_000_000, 1, -250)


def test_the_body_sizes_are_those_of_gt_icd() -> None:
    assert GPS_HEARTBEAT.size == 8 + 1 + 4
    assert FRAME_ACK.size == 4 + 4 + 1 + 1 + 2
    assert LOOK_EXECUTED.size == 4 + 4 + 8 + 1 + 2
    assert DETECTION.size == 4 + 1 + 8 + 4 + 4 + 4 + 4 + 2
    assert OP_MODE.size == 1 + 4 + 8


def test_frame_ack_bytes() -> None:
    assert pack_frame_ack(ACK) == bytes.fromhex("0000002a0000000702010201")
    assert unpack_frame_ack(pack_frame_ack(ACK)) == ACK


def test_look_executed_bytes() -> None:
    raw = pack_look_executed(EXECUTED)
    assert raw[:8] == bytes.fromhex("000003e900000007")
    assert raw[16:] == bytes.fromhex("010009")
    assert unpack_look_executed(raw) == EXECUTED


def test_detection_bytes() -> None:
    raw = pack_detection(DETECT)
    assert raw[:5] == bytes.fromhex("000003e903")
    assert raw[-2:] == (-125).to_bytes(2, "big", signed=True)
    assert unpack_detection(raw) == DETECT


def test_op_mode_bytes() -> None:
    raw = pack_op_mode(OP)
    assert raw[:5] == bytes.fromhex("030000002a")
    assert unpack_op_mode(raw) == OP


def test_gps_heartbeat_bytes() -> None:
    assert pack_gps_heartbeat(HEARTBEAT)[-5:] == bytes.fromhex("01ffffff06")
    assert unpack_gps_heartbeat(pack_gps_heartbeat(HEARTBEAT)) == HEARTBEAT


def test_look_cancel_with_ids_and_the_whole_frame_form() -> None:
    some = LookCancel(42, 7, (1001, 1002, 0xFFFF_FFFF))
    raw = pack_look_cancel(some)
    assert raw == bytes.fromhex("0000002a0000000703000003e9000003eaffffffff")
    assert unpack_look_cancel(raw) == some
    whole = LookCancel(42, 7, ())  # n = 0 means the whole frame
    assert pack_look_cancel(whole) == bytes.fromhex("0000002a0000000700")
    assert unpack_look_cancel(pack_look_cancel(whole)) == whole


@pytest.mark.parametrize(
    ("raw", "unpack"),
    [
        (pack_frame_ack(ACK), unpack_frame_ack),
        (pack_look_executed(EXECUTED), unpack_look_executed),
        (pack_detection(DETECT), unpack_detection),
        (pack_op_mode(OP), unpack_op_mode),
        (pack_gps_heartbeat(HEARTBEAT), unpack_gps_heartbeat),
        (pack_look_cancel(LookCancel(1, 2, (3, 4))), unpack_look_cancel),
    ],
)
def test_a_short_or_long_body_is_a_length_mismatch(
    raw: bytes, unpack: Callable[[bytes], object]
) -> None:
    for bad in (raw[:-1], raw + b"\x00", b""):
        with pytest.raises(LengthMismatch):
            unpack(bad)


def test_look_cancel_whose_n_disagrees_with_the_length_is_refused() -> None:
    raw = bytearray(pack_look_cancel(LookCancel(1, 2, (3, 4))))
    raw[8] = 3  # n says three ids, two follow
    with pytest.raises(LengthMismatch):
        unpack_look_cancel(bytes(raw))


def test_unknown_enumeration_values_are_refused_on_decode() -> None:
    with pytest.raises(IcdFieldOutOfRange):
        unpack_frame_ack(bytes.fromhex("0000002a0000000702020000"))
    with pytest.raises(IcdFieldOutOfRange):
        unpack_look_executed(bytes(16) + bytes.fromhex("030000"))
    for cmd in (0, 5):
        with pytest.raises(IcdFieldOutOfRange):
            unpack_op_mode(bytes([cmd]) + bytes(12))


def test_a_raw_int_outside_the_enumeration_is_refused_on_encode() -> None:
    with pytest.raises(IcdFieldOutOfRange):
        pack_op_mode(OpMode(9, 1, 1))  # type: ignore[arg-type]  # the wrong value on purpose
    with pytest.raises(IcdFieldOutOfRange) as caught:
        pack_frame_ack(FrameAck(1, 1, 0, 7, 0))  # type: ignore[arg-type]
    assert (caught.value.field, caught.value.low, caught.value.high) == ("status", 0, 1)


def test_detection_angles_are_range_checked_both_ways() -> None:
    raw = pack_detection(DETECT)
    az_at = 5 + 8  # look_id u32, det_idx u8, t_us i64
    for value, ok in ((359_999, True), (360_000, False)):
        patched = raw[:az_at] + value.to_bytes(4, "big") + raw[az_at + 4 :]
        if ok:
            assert unpack_detection(patched).az_mdeg == value
        else:
            with pytest.raises(IcdFieldOutOfRange):
                unpack_detection(patched)
    with pytest.raises(IcdFieldOutOfRange):
        pack_detection(Detection(1, 0, 0, 0, 90_001, 0, 0, 0))


@pytest.mark.parametrize(
    ("make", "field"),
    [
        (lambda: pack_frame_ack(FrameAck(1 << 32, 0, 0, AckStatus.OK, 0)), "experiment_id"),
        (lambda: pack_frame_ack(FrameAck(0, 0, 256, AckStatus.OK, 0)), "frag_idx"),
        (lambda: pack_frame_ack(FrameAck(0, 0, 0, AckStatus.OK, 65_536)), "reason"),
        (lambda: pack_look_cancel(LookCancel(0, 0, (1 << 32,))), "look_id"),
        (lambda: pack_look_cancel(LookCancel(0, 0, (0,) * 256)), "n"),
        (lambda: pack_gps_heartbeat(GpsHeartbeat(0, 256, 0)), "pps_locked"),
        (lambda: pack_gps_heartbeat(GpsHeartbeat(0, 0, 1 << 31)), "offset_ns"),
        (lambda: pack_detection(Detection(0, 0, 0, 0, 0, 0, 0, 1 << 15)), "snr_cdb"),
        (lambda: pack_detection(Detection(0, 0, 0, 0, 0, 0, -(1 << 31) - 1, 0)), "doppler_hz"),
        (lambda: pack_look_executed(LookExecuted(0, -1, 0, ExecStatus.DONE, 0)), "frame_id"),
        (lambda: pack_op_mode(OpMode(OpCmd.START, 0, 1 << 63)), "at_us"),
    ],
)
def test_every_field_is_range_checked_never_wrapped(make: Callable[[], bytes], field: str) -> None:
    with pytest.raises(IcdFieldOutOfRange) as caught:
        make()
    assert caught.value.field == field
