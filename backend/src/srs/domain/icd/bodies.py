"""The six fixed-layout ICD v3 bodies as bytes and back (P05 S2; layouts from GT_ICD).

New code. Big-endian (GT_ICD): GPS_HEARTBEAT 0x10 (`gps_utc_us i64, pps_locked u8, offset_ns
i32`, ICD-01 vector) and the draft bodies FRAME_ACK 0x08, LOOK_CANCEL 0x12, LOOK_EXECUTED 0x13,
DETECTION 0x0A and OP_MODE 0x04 (frozen by the loop, provisional until the hardware team
confirms; round trip only). The FRAME_PLAN 0x11 body is `frame_plan.py`.

Each `pack_*` range-checks every field against its wire type (`IcdFieldOutOfRange`); each
`unpack_*` is strict: the length must match the layout exactly (`LengthMismatch`, never a partial
object), enumerations and angles must be in range, so `pack(unpack(b)) == b`.
"""

from __future__ import annotations

import struct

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
from srs.domain.icd.wire import (
    AZ_MAX_MDEG,
    EL_LIMIT_MDEG,
    I16_MAX,
    I16_MIN,
    I32_MAX,
    I32_MIN,
    I64_MAX,
    I64_MIN,
    U8_MAX,
    U16_MAX,
    U32_MAX,
    check,
)

GPS_HEARTBEAT = struct.Struct(">qBi")
FRAME_ACK = struct.Struct(">IIBBH")
LOOK_CANCEL_HEADER = struct.Struct(">IIB")
LOOK_ID = struct.Struct(">I")
LOOK_EXECUTED = struct.Struct(">IIqBH")
DETECTION = struct.Struct(">IBqiiIih")
OP_MODE = struct.Struct(">BIq")


def _exact(data: bytes, layout: struct.Struct, what: str) -> None:
    if len(data) != layout.size:
        raise LengthMismatch(f"{what}: body is {len(data)} B, layout is {layout.size} B")


def _enum[E: (AckStatus, ExecStatus, OpCmd)](kind: type[E], field: str, value: int) -> E:
    """The member of `kind` with `value`, else `IcdFieldOutOfRange` over the member range."""
    try:
        return kind(value)
    except ValueError:
        values = [member.value for member in kind]
        raise IcdFieldOutOfRange(field, value, min(values), max(values)) from None


def pack_gps_heartbeat(msg: GpsHeartbeat) -> bytes:
    return GPS_HEARTBEAT.pack(
        check("gps_utc_us", msg.gps_utc_us, I64_MIN, I64_MAX),
        check("pps_locked", msg.pps_locked, 0, U8_MAX),
        check("offset_ns", msg.offset_ns, I32_MIN, I32_MAX),
    )


def unpack_gps_heartbeat(data: bytes) -> GpsHeartbeat:
    _exact(data, GPS_HEARTBEAT, "GPS_HEARTBEAT")
    return GpsHeartbeat(*GPS_HEARTBEAT.unpack(data))


def pack_frame_ack(msg: FrameAck) -> bytes:
    return FRAME_ACK.pack(
        check("experiment_id", msg.experiment_id, 0, U32_MAX),
        check("frame_id", msg.frame_id, 0, U32_MAX),
        check("frag_idx", msg.frag_idx, 0, U8_MAX),
        _enum(AckStatus, "status", int(msg.status)).value,
        check("reason", msg.reason, 0, U16_MAX),
    )


def unpack_frame_ack(data: bytes) -> FrameAck:
    _exact(data, FRAME_ACK, "FRAME_ACK")
    experiment_id, frame_id, frag_idx, status, reason = FRAME_ACK.unpack(data)
    return FrameAck(experiment_id, frame_id, frag_idx, _enum(AckStatus, "status", status), reason)


def pack_look_cancel(msg: LookCancel) -> bytes:
    header = LOOK_CANCEL_HEADER.pack(
        check("experiment_id", msg.experiment_id, 0, U32_MAX),
        check("frame_id", msg.frame_id, 0, U32_MAX),
        check("n", len(msg.look_ids), 0, U8_MAX),
    )
    ids = (LOOK_ID.pack(check("look_id", look_id, 0, U32_MAX)) for look_id in msg.look_ids)
    return header + b"".join(ids)


def unpack_look_cancel(data: bytes) -> LookCancel:
    size = LOOK_CANCEL_HEADER.size
    if len(data) < size:
        raise LengthMismatch(f"LOOK_CANCEL: body is {len(data)} B, header is {size} B")
    experiment_id, frame_id, n = LOOK_CANCEL_HEADER.unpack_from(data)
    if len(data) != size + LOOK_ID.size * n:
        raise LengthMismatch(
            f"LOOK_CANCEL: n {n} needs {size + LOOK_ID.size * n} B, got {len(data)}"
        )
    ids = tuple(LOOK_ID.unpack_from(data, size + LOOK_ID.size * i)[0] for i in range(n))
    return LookCancel(experiment_id, frame_id, ids)


def pack_look_executed(msg: LookExecuted) -> bytes:
    return LOOK_EXECUTED.pack(
        check("look_id", msg.look_id, 0, U32_MAX),
        check("frame_id", msg.frame_id, 0, U32_MAX),
        check("t_exec_us", msg.t_exec_us, I64_MIN, I64_MAX),
        _enum(ExecStatus, "status", int(msg.status)).value,
        check("reason", msg.reason, 0, U16_MAX),
    )


def unpack_look_executed(data: bytes) -> LookExecuted:
    _exact(data, LOOK_EXECUTED, "LOOK_EXECUTED")
    look_id, frame_id, t_exec_us, status, reason = LOOK_EXECUTED.unpack(data)
    return LookExecuted(look_id, frame_id, t_exec_us, _enum(ExecStatus, "status", status), reason)


def pack_detection(msg: Detection) -> bytes:
    return DETECTION.pack(
        check("look_id", msg.look_id, 0, U32_MAX),
        check("det_idx", msg.det_idx, 0, U8_MAX),
        check("t_us", msg.t_us, I64_MIN, I64_MAX),
        check("az_mdeg", msg.az_mdeg, 0, AZ_MAX_MDEG),
        check("el_mdeg", msg.el_mdeg, -EL_LIMIT_MDEG, EL_LIMIT_MDEG),
        check("range_m", msg.range_m, 0, U32_MAX),
        check("doppler_hz", msg.doppler_hz, I32_MIN, I32_MAX),
        check("snr_cdb", msg.snr_cdb, I16_MIN, I16_MAX),
    )


def unpack_detection(data: bytes) -> Detection:
    _exact(data, DETECTION, "DETECTION")
    msg = Detection(*DETECTION.unpack(data))
    pack_detection(msg)  # angle ranges: the other widths hold by construction
    return msg


def pack_op_mode(msg: OpMode) -> bytes:
    return OP_MODE.pack(
        _enum(OpCmd, "cmd", int(msg.cmd)).value,
        check("experiment_id", msg.experiment_id, 0, U32_MAX),
        check("at_us", msg.at_us, I64_MIN, I64_MAX),
    )


def unpack_op_mode(data: bytes) -> OpMode:
    _exact(data, OP_MODE, "OP_MODE")
    cmd, experiment_id, at_us = OP_MODE.unpack(data)
    return OpMode(_enum(OpCmd, "cmd", cmd), experiment_id, at_us)
