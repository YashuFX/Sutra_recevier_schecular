"""The FRAME_PLAN 0x11 **body** as bytes, back again, and the digest (P05 S1 / S2; GT_ICD).

New code. Layout (big-endian, GT_ICD): a 20 B body header `experiment_id u32, frame_id u32,
t_frame_us i64, n_looks u8, flags u8, frag_idx u8, frag_cnt u8`; per look 40 B `look_id u32,
task_id u32, class u8, waveform_id u16, n_rx u8, t_start_us i64, dwell_us u32, tx_az_mdeg i32,
tx_el_mdeg i32, gate_start_m u32, gate_end_m u32`; then `n_rx` rx entries of 4 B
`az_off_mdeg i16, el_off_mdeg i16`. The 18 B message header and the CRC trailer are the codec's
(`codec.py`) and wrap these bytes.

`frame_plan_digest` is the sha256 of the **unfragmented** body (`frag_idx` 0, `frag_cnt` 1), so
it is a function of the plan alone: header `seq` / `timestamp_us` and the fragment indices are
never inputs. Every field is range-checked against its wire type and raises `IcdFieldOutOfRange`
(never a silent wrap); the codec does not enforce `max_rx_per_frame`, the compiler does.

`unpack_frame_plan_body` is the strict inverse: a short body, trailing bytes, a look or rx count
that disagrees with the length (`LengthMismatch`), `n_rx` 0, an angle outside its range
(`IcdFieldOutOfRange`) or `frag_idx` >= `frag_cnt` (`FragmentError`) is refused, never a partial
plan, so `pack(unpack(b)) == b` for every accepted `b`.

ASSUMPTION: az is 0..359 999 mdeg (360 000 is the same direction as 0 and the compiler wraps it,
D13); `n_looks` is a u8, so a frame holds at most 255 looks on the wire (see FND-021).
"""

from __future__ import annotations

import hashlib
import struct

from srs.domain.icd.errors import FragmentError, LengthMismatch
from srs.domain.icd.messages import FramePlanBody, FramePlanFragment, PlanLook, RxEntry
from srs.domain.icd.wire import (
    AZ_MAX_MDEG,
    EL_LIMIT_MDEG,
    I16_MAX,
    I16_MIN,
    I64_MAX,
    I64_MIN,
    U8_MAX,
    U16_MAX,
    U32_MAX,
    check,
)

BODY_HEADER = struct.Struct(">IIqBBBB")
LOOK_FIXED = struct.Struct(">IIBHBqIiiII")
RX_ENTRY = struct.Struct(">hh")
BODY_HEADER_SIZE = BODY_HEADER.size  # 20 B (GT_ICD)
LOOK_FIXED_SIZE = LOOK_FIXED.size  # 40 B
RX_ENTRY_SIZE = RX_ENTRY.size  # 4 B

UNFRAGMENTED = (0, 1)  # (frag_idx, frag_cnt) of the whole plan


def _pack_rx(entry: RxEntry) -> bytes:
    return RX_ENTRY.pack(
        check("az_off_mdeg", entry.az_off_mdeg, I16_MIN, I16_MAX),
        check("el_off_mdeg", entry.el_off_mdeg, I16_MIN, I16_MAX),
    )


def _look_fields(look: PlanLook) -> tuple[int, ...]:
    """The 11 fixed fields of a look in wire order, each range-checked against its wire type."""
    return (
        check("look_id", look.look_id, 0, U32_MAX),
        check("task_id", look.task_id, 0, U32_MAX),
        check("class", look.class_id, 0, U8_MAX),
        check("waveform_id", look.waveform_id, 0, U16_MAX),
        check("n_rx", look.n_rx, 1, U8_MAX),
        check("t_start_us", look.t_start_us, I64_MIN, I64_MAX),
        check("dwell_us", look.dwell_us, 0, U32_MAX),
        check("tx_az_mdeg", look.tx_az_mdeg, 0, AZ_MAX_MDEG),
        check("tx_el_mdeg", look.tx_el_mdeg, -EL_LIMIT_MDEG, EL_LIMIT_MDEG),
        check("gate_start_m", look.gate_start_m, 0, U32_MAX),
        check("gate_end_m", look.gate_end_m, 0, U32_MAX),
    )


def _pack_look(look: PlanLook) -> bytes:
    fixed = LOOK_FIXED.pack(*_look_fields(look))
    return fixed + b"".join(_pack_rx(entry) for entry in look.rx)


def check_fragment(frag_idx: int, frag_cnt: int) -> None:
    """`frag_cnt` 1..255 and `frag_idx` < `frag_cnt`, else a typed error (never a wrap)."""
    check("frag_cnt", frag_cnt, 1, U8_MAX)
    check("frag_idx", frag_idx, 0, U8_MAX)
    if frag_idx >= frag_cnt:
        raise FragmentError(f"frag_idx {frag_idx} is not below frag_cnt {frag_cnt}")


def pack_frame_plan_body(
    body: FramePlanBody, frag_idx: int = UNFRAGMENTED[0], frag_cnt: int = UNFRAGMENTED[1]
) -> bytes:
    """The body bytes of `body` as fragment `frag_idx` of `frag_cnt` (default: unfragmented)."""
    check_fragment(frag_idx, frag_cnt)
    header = BODY_HEADER.pack(
        check("experiment_id", body.experiment_id, 0, U32_MAX),
        check("frame_id", body.frame_id, 0, U32_MAX),
        check("t_frame_us", body.t_frame_us, I64_MIN, I64_MAX),
        check("n_looks", len(body.looks), 0, U8_MAX),
        check("flags", body.flags, 0, U8_MAX),
        frag_idx,
        frag_cnt,
    )
    return header + b"".join(_pack_look(look) for look in body.looks)


def frame_plan_digest(body: FramePlanBody) -> str:
    """sha256 hex of the unfragmented body bytes: the identity of a plan on the wire (CMP-02)."""
    return hashlib.sha256(pack_frame_plan_body(body)).hexdigest()


def _take(data: bytes, offset: int, size: int, what: str) -> int:
    """The end offset of `size` bytes at `offset`, or `LengthMismatch` if `data` is shorter."""
    end = offset + size
    if end > len(data):
        raise LengthMismatch(f"{what}: needs {size} B at {offset}, body has {len(data)} B")
    return end


def _unpack_look(data: bytes, offset: int) -> tuple[PlanLook, int]:
    end = _take(data, offset, LOOK_FIXED_SIZE, "look")
    fixed = LOOK_FIXED.unpack_from(data, offset)
    look_id, task_id, class_id, waveform_id, n_rx, t_start_us, dwell_us = fixed[:7]
    tx_az, tx_el, gate_start_m, gate_end_m = fixed[7:]
    check("n_rx", n_rx, 1, U8_MAX)
    rx_end = _take(data, end, RX_ENTRY_SIZE * n_rx, "rx entries")
    rx = tuple(RxEntry(*RX_ENTRY.unpack_from(data, o)) for o in range(end, rx_end, RX_ENTRY_SIZE))
    look = PlanLook(
        look_id=look_id,
        task_id=task_id,
        class_id=class_id,
        waveform_id=waveform_id,
        t_start_us=t_start_us,
        dwell_us=dwell_us,
        tx_az_mdeg=tx_az,
        tx_el_mdeg=tx_el,
        gate_start_m=gate_start_m,
        gate_end_m=gate_end_m,
        rx=rx,
    )
    _look_fields(look)  # angle ranges (the unsigned and signed widths hold by construction)
    return look, rx_end


def unpack_frame_plan_body(data: bytes) -> FramePlanFragment:
    """Strict inverse of `pack_frame_plan_body`: the fragment and its share of the looks."""
    _take(data, 0, BODY_HEADER_SIZE, "body header")
    experiment_id, frame_id, t_frame_us, n_looks, flags, frag_idx, frag_cnt = (
        BODY_HEADER.unpack_from(data)
    )
    check_fragment(frag_idx, frag_cnt)
    offset = BODY_HEADER_SIZE
    looks: list[PlanLook] = []
    for _ in range(n_looks):
        look, offset = _unpack_look(data, offset)
        looks.append(look)
    if offset != len(data):
        raise LengthMismatch(f"body: {len(data) - offset} trailing bytes after {n_looks} looks")
    body = FramePlanBody(experiment_id, frame_id, t_frame_us, tuple(looks), flags)
    return FramePlanFragment(body, frag_idx, frag_cnt)
