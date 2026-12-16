"""The FRAME_PLAN 0x11 **body** as bytes, and the digest over it (P05 S1; GT_ICD, DEC-029 rule 5).

New code. Layout (big-endian, GT_ICD): a 20 B body header `experiment_id u32, frame_id u32,
t_frame_us i64, n_looks u8, flags u8, frag_idx u8, frag_cnt u8`; per look 40 B `look_id u32,
task_id u32, class u8, waveform_id u16, n_rx u8, t_start_us i64, dwell_us u32, tx_az_mdeg i32,
tx_el_mdeg i32, gate_start_m u32, gate_end_m u32`; then `n_rx` rx entries of 4 B
`az_off_mdeg i16, el_off_mdeg i16`. The 18 B message header and the CRC trailer are the codec's
(P05 S2) and wrap these bytes.

`frame_plan_digest` is the sha256 of the **unfragmented** body (`frag_idx` 0, `frag_cnt` 1), so
it is a function of the plan alone: header `seq` / `timestamp_us` and the fragment indices are
never inputs. Every field is range-checked against its wire type and raises `IcdFieldOutOfRange`
(never a silent wrap); the codec does not enforce `max_rx_per_frame`, the compiler does.

ASSUMPTION: az is 0..359 999 mdeg (360 000 is the same direction as 0 and the compiler wraps it,
D13); `n_looks` is a u8, so a frame holds at most 255 looks on the wire (see FND-021).
"""

from __future__ import annotations

import hashlib
import struct

from srs.domain.icd.errors import IcdFieldOutOfRange
from srs.domain.icd.messages import FramePlanBody, PlanLook, RxEntry

BODY_HEADER = struct.Struct(">IIqBBBB")
LOOK_FIXED = struct.Struct(">IIBHBqIiiII")
RX_ENTRY = struct.Struct(">hh")
BODY_HEADER_SIZE = BODY_HEADER.size  # 20 B (GT_ICD)
LOOK_FIXED_SIZE = LOOK_FIXED.size  # 40 B
RX_ENTRY_SIZE = RX_ENTRY.size  # 4 B

U8_MAX = 0xFF
U16_MAX = 0xFFFF
U32_MAX = 0xFFFF_FFFF
I16_MIN, I16_MAX = -(1 << 15), (1 << 15) - 1
I64_MIN, I64_MAX = -(1 << 63), (1 << 63) - 1
AZ_MAX_MDEG = 359_999  # 0 .. 359.999 deg
EL_LIMIT_MDEG = 90_000  # -90 .. 90 deg
UNFRAGMENTED = (0, 1)  # (frag_idx, frag_cnt) of the whole plan


def _check(field: str, value: int, low: int, high: int) -> int:
    if not low <= value <= high:
        raise IcdFieldOutOfRange(field, value, low, high)
    return value


def _pack_rx(entry: RxEntry) -> bytes:
    return RX_ENTRY.pack(
        _check("az_off_mdeg", entry.az_off_mdeg, I16_MIN, I16_MAX),
        _check("el_off_mdeg", entry.el_off_mdeg, I16_MIN, I16_MAX),
    )


def _pack_look(look: PlanLook) -> bytes:
    fixed = LOOK_FIXED.pack(
        _check("look_id", look.look_id, 0, U32_MAX),
        _check("task_id", look.task_id, 0, U32_MAX),
        _check("class", look.class_id, 0, U8_MAX),
        _check("waveform_id", look.waveform_id, 0, U16_MAX),
        _check("n_rx", look.n_rx, 1, U8_MAX),
        _check("t_start_us", look.t_start_us, I64_MIN, I64_MAX),
        _check("dwell_us", look.dwell_us, 0, U32_MAX),
        _check("tx_az_mdeg", look.tx_az_mdeg, 0, AZ_MAX_MDEG),
        _check("tx_el_mdeg", look.tx_el_mdeg, -EL_LIMIT_MDEG, EL_LIMIT_MDEG),
        _check("gate_start_m", look.gate_start_m, 0, U32_MAX),
        _check("gate_end_m", look.gate_end_m, 0, U32_MAX),
    )
    return fixed + b"".join(_pack_rx(entry) for entry in look.rx)


def pack_frame_plan_body(
    body: FramePlanBody, frag_idx: int = UNFRAGMENTED[0], frag_cnt: int = UNFRAGMENTED[1]
) -> bytes:
    """The body bytes of `body` as fragment `frag_idx` of `frag_cnt` (default: unfragmented)."""
    header = BODY_HEADER.pack(
        _check("experiment_id", body.experiment_id, 0, U32_MAX),
        _check("frame_id", body.frame_id, 0, U32_MAX),
        _check("t_frame_us", body.t_frame_us, I64_MIN, I64_MAX),
        _check("n_looks", len(body.looks), 0, U8_MAX),
        _check("flags", body.flags, 0, U8_MAX),
        _check("frag_idx", frag_idx, 0, U8_MAX),
        _check("frag_cnt", frag_cnt, 1, U8_MAX),
    )
    return header + b"".join(_pack_look(look) for look in body.looks)


def frame_plan_digest(body: FramePlanBody) -> str:
    """sha256 hex of the unfragmented body bytes: the identity of a plan on the wire (CMP-02)."""
    return hashlib.sha256(pack_frame_plan_body(body)).hexdigest()
