"""ICD v3 datagram framing: 18 B header, payload, CRC32 trailer; encode and strict decode.

Ported (framing pattern only) from SUTRA `suTra_simulation/sch_sim/sch_sim/hwsim/codec_v2.py`
(`compute_crc`, `parse_command`: fixed header struct, size check before any field is trusted,
CRC over the framed bytes, a typed reject per cause; RULES R1.6). V3 differs on every field, so
the layout is new, from `loop_dev_plan/golden_tests/GT_ICD.md`: big-endian, header `sync u16
0xA55A, version u8 3, type u8, seq u32, timestamp_us i64, payload_len u16` (18 B), trailer
`crc32 u32` (zlib / IEEE 802.3) over header and payload (22 B overhead), instead of V2's
little-endian 26 B header and 1-byte XOR.

Reject order of `decode_datagram` (ICD-04): sync, version, length, CRC, type. Each is a typed
error (`BadSync`, `BadVersion`, `LengthMismatch`, `CrcError`, `UnknownType`); the type is looked up
only after the CRC, so a corrupted type byte is a `CrcError`, and an unknown type with a valid CRC
is an `UnknownType`. A body that disagrees with its own counts is a `LengthMismatch` too. A
datagram is decoded whole or not at all (ICD-05).

Pure: bytes in, bytes out, no clock, no socket (sockets are P08). The codec does not enforce the
MTU (`fragment.py` does) nor `max_rx_per_frame` (the compiler does).
"""

from __future__ import annotations

import struct
import zlib
from collections.abc import Callable
from enum import IntEnum

from srs.domain.icd.bodies import (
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
from srs.domain.icd.errors import BadSync, BadVersion, CrcError, LengthMismatch, UnknownType
from srs.domain.icd.frame_plan import pack_frame_plan_body, unpack_frame_plan_body
from srs.domain.icd.messages import (
    Datagram,
    Detection,
    FrameAck,
    FramePlanFragment,
    GpsHeartbeat,
    IcdMessage,
    LookCancel,
    LookExecuted,
    OpMode,
)
from srs.domain.icd.wire import I64_MAX, I64_MIN, U8_MAX, U16_MAX, U32_MAX, check

SYNC = 0xA55A
VERSION = 3
SYNC_BYTES = SYNC.to_bytes(2, "big")
HEADER = struct.Struct(">HBBIqH")
TRAILER = struct.Struct(">I")
VERSION_OFFSET = 2  # after the u16 sync
HEADER_SIZE = HEADER.size  # 18 B (GT_ICD)
TRAILER_SIZE = TRAILER.size  # 4 B
OVERHEAD = HEADER_SIZE + TRAILER_SIZE  # 22 B


class MsgType(IntEnum):
    """The seven ICD v3 message types (GT_ICD)."""

    OP_MODE = 0x04
    FRAME_ACK = 0x08
    DETECTION = 0x0A
    GPS_HEARTBEAT = 0x10
    FRAME_PLAN = 0x11
    LOOK_CANCEL = 0x12
    LOOK_EXECUTED = 0x13


def compute_crc(data: bytes) -> int:
    """CRC32 (zlib / IEEE 802.3), unsigned; `crc32(b"123456789")` is 0xCBF43926."""
    return zlib.crc32(data) & U32_MAX


def build_frame(type_byte: int, seq: int, timestamp_us: int, payload: bytes) -> bytes:
    """Header, `payload` and CRC32 trailer. `type_byte` is any u8 (the decoder refuses unknown)."""
    header = HEADER.pack(
        SYNC,
        VERSION,
        check("type", type_byte, 0, U8_MAX),
        check("seq", seq, 0, U32_MAX),
        check("timestamp_us", timestamp_us, I64_MIN, I64_MAX),
        check("payload_len", len(payload), 0, U16_MAX),
    )
    framed = header + payload
    return framed + TRAILER.pack(compute_crc(framed))


def _payload_of(message: IcdMessage) -> tuple[MsgType, bytes]:
    match message:
        case FramePlanFragment():
            msg_type = MsgType.FRAME_PLAN
            payload = pack_frame_plan_body(message.body, message.frag_idx, message.frag_cnt)
        case GpsHeartbeat():
            msg_type, payload = MsgType.GPS_HEARTBEAT, pack_gps_heartbeat(message)
        case FrameAck():
            msg_type, payload = MsgType.FRAME_ACK, pack_frame_ack(message)
        case LookCancel():
            msg_type, payload = MsgType.LOOK_CANCEL, pack_look_cancel(message)
        case LookExecuted():
            msg_type, payload = MsgType.LOOK_EXECUTED, pack_look_executed(message)
        case Detection():
            msg_type, payload = MsgType.DETECTION, pack_detection(message)
        case OpMode():
            msg_type, payload = MsgType.OP_MODE, pack_op_mode(message)
    return msg_type, payload


_UNPACKERS: dict[MsgType, Callable[[bytes], IcdMessage]] = {
    MsgType.FRAME_PLAN: unpack_frame_plan_body,
    MsgType.GPS_HEARTBEAT: unpack_gps_heartbeat,
    MsgType.FRAME_ACK: unpack_frame_ack,
    MsgType.LOOK_CANCEL: unpack_look_cancel,
    MsgType.LOOK_EXECUTED: unpack_look_executed,
    MsgType.DETECTION: unpack_detection,
    MsgType.OP_MODE: unpack_op_mode,
}


def encode_datagram(datagram: Datagram) -> bytes:
    """The wire bytes of `datagram`; a field outside its wire type is `IcdFieldOutOfRange`."""
    msg_type, payload = _payload_of(datagram.message)
    return build_frame(msg_type, datagram.seq, datagram.timestamp_us, payload)


def _check_sync_and_version(raw: bytes) -> None:
    sync = raw[:2]
    if sync != SYNC_BYTES[: len(sync)]:
        raise BadSync(f"sync is {sync.hex()}, want {SYNC_BYTES.hex()}")
    if len(raw) >= VERSION_OFFSET + 1 and raw[VERSION_OFFSET] != VERSION:
        raise BadVersion(f"version is {raw[VERSION_OFFSET]}, want {VERSION}")


def parse_frame(raw: bytes) -> tuple[int, int, int, bytes]:
    """Validate the framing (sync, version, length, CRC): `(type, seq, timestamp_us, payload)`."""
    _check_sync_and_version(raw)
    if len(raw) < OVERHEAD:
        raise LengthMismatch(f"datagram is {len(raw)} B, the minimum is {OVERHEAD} B")
    _, _, type_byte, seq, timestamp_us, payload_len = HEADER.unpack_from(raw)
    if len(raw) != OVERHEAD + payload_len:
        raise LengthMismatch(f"payload_len {payload_len} but datagram is {len(raw)} B")
    (crc,) = TRAILER.unpack_from(raw, len(raw) - TRAILER_SIZE)
    if crc != compute_crc(raw[:-TRAILER_SIZE]):
        raise CrcError(f"crc32 is {crc:#010x}, computed {compute_crc(raw[:-TRAILER_SIZE]):#010x}")
    return type_byte, seq, timestamp_us, raw[HEADER_SIZE:-TRAILER_SIZE]


def decode_datagram(raw: bytes) -> Datagram:
    """The datagram in `raw`, or the first reject reason (sync, version, length, CRC, type)."""
    type_byte, seq, timestamp_us, payload = parse_frame(raw)
    try:
        msg_type = MsgType(type_byte)
    except ValueError:
        raise UnknownType(f"type {type_byte:#04x} is not an ICD v3 message type") from None
    return Datagram(seq, timestamp_us, _UNPACKERS[msg_type](payload))
