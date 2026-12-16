"""Hypothesis strategies for "random valid messages of every type" (ICD-06, P05 D13).

The valid range of every field, as the wire types and GT_ICD allow it:
- ids and counts: u8 0..255, u16 0..65 535, u32 0..4 294 967 295;
- times: i64 (any value); `t_start_us`, `t_frame_us`, `t_us`, `at_us`, `gps_utc_us`;
- signed: i16 offsets (rx, snr_cdb) -32 768..32 767, i32 (`doppler_hz`, `offset_ns`);
- angles in whole mdeg: az 0..359 999 (360 000 is the compiler's wrap to 0), el -90 000..90 000;
- FRAME_PLAN look: `n_rx` >= 1 (0 is a typed refusal, so valid messages never draw it; the
  strategy draws 1..MAX_RX, the wire allows 255), `flags` any u8 carried as-is, `n_looks` is the
  length of the looks drawn (0 is a valid empty plan), `frag_idx` < `frag_cnt` (1..255);
- LOOK_CANCEL: any number of ids, 0 = the whole frame;
- enumerations: FRAME_ACK status 0/1, LOOK_EXECUTED status 0..2, OP_MODE cmd 1..4;
- `seq` u32, `timestamp_us` i64.
The codec does not enforce `max_rx_per_frame`, so a plan may carry 7 entries on every look.
"""

from __future__ import annotations

from hypothesis import strategies as st

from srs.domain.icd.messages import (
    AckStatus,
    Datagram,
    Detection,
    ExecStatus,
    FrameAck,
    FramePlanBody,
    FramePlanFragment,
    GpsHeartbeat,
    IcdMessage,
    LookCancel,
    LookExecuted,
    OpCmd,
    OpMode,
    PlanLook,
    RxEntry,
)

MAX_RX = 9  # the wire allows 255; 9 keeps examples small and covers the 1 and 7 of the compiler
MAX_LOOKS = 4
MAX_CANCEL_IDS = 12

U8 = st.integers(0, 0xFF)
U16 = st.integers(0, 0xFFFF)
U32 = st.integers(0, 0xFFFF_FFFF)
I16 = st.integers(-(1 << 15), (1 << 15) - 1)
I32 = st.integers(-(1 << 31), (1 << 31) - 1)
I64 = st.integers(-(1 << 63), (1 << 63) - 1)
AZ = st.integers(0, 359_999)
EL = st.integers(-90_000, 90_000)

rx_entries = st.builds(RxEntry, I16, I16)
plan_looks = st.builds(
    PlanLook,
    look_id=U32,
    task_id=U32,
    class_id=U8,
    waveform_id=U16,
    t_start_us=I64,
    dwell_us=U32,
    tx_az_mdeg=AZ,
    tx_el_mdeg=EL,
    gate_start_m=U32,
    gate_end_m=U32,
    rx=st.lists(rx_entries, min_size=1, max_size=MAX_RX).map(tuple),
)
frame_plan_bodies = st.builds(
    FramePlanBody,
    experiment_id=U32,
    frame_id=U32,
    t_frame_us=I64,
    looks=st.lists(plan_looks, max_size=MAX_LOOKS).map(tuple),
    flags=U8,
)


@st.composite
def frame_plan_fragments(draw: st.DrawFn) -> FramePlanFragment:
    frag_cnt = draw(st.integers(1, 0xFF))
    return FramePlanFragment(draw(frame_plan_bodies), draw(st.integers(0, frag_cnt - 1)), frag_cnt)


# One strategy per message type, keyed by the type byte (no filtering: every type is drawn).
BY_TYPE: dict[int, st.SearchStrategy[IcdMessage]] = {
    0x11: frame_plan_fragments(),
    0x10: st.builds(GpsHeartbeat, I64, U8, I32),
    0x08: st.builds(FrameAck, U32, U32, U8, st.sampled_from(AckStatus), U16),
    0x12: st.builds(LookCancel, U32, U32, st.lists(U32, max_size=MAX_CANCEL_IDS).map(tuple)),
    0x13: st.builds(LookExecuted, U32, U32, I64, st.sampled_from(ExecStatus), U16),
    0x0A: st.builds(Detection, U32, U8, I64, AZ, EL, U32, I32, I16),
    0x04: st.builds(OpMode, st.sampled_from(OpCmd), U32, I64),
}
messages = st.one_of(*BY_TYPE.values())
datagrams = st.builds(Datagram, U32, I64, messages)
