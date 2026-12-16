"""ICD v3 message values: the FRAME_PLAN body (P05 S1) and the other six types (S2).

New code, layouts from `loop_dev_plan/golden_tests/GT_ICD.md`. Pure and stdlib only: the
compiler imports this module and the codec packs it, but `icd` never imports `compiler`, `tier2`,
`tier1` or `orbit` (import-linter `a1-icd-isolated`, P05 D9). Angles are whole millidegrees,
ranges whole metres and times whole microseconds UTC (RULES R4.4); the wire types are the
unsigned and signed widths of GT_ICD, checked by the packer (`frame_plan.py`), not here.

`FramePlanBody` is what the sha256 digest covers (P05 D6): experiment, frame, t_frame, looks and
their rx entries. The header `seq` / `timestamp_us` and the fragment `frag_idx` / `frag_cnt` are
not part of it, so a resend or a re-fragmentation of the same plan has the same digest.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import IntEnum


@dataclass(frozen=True, slots=True)
class RxEntry:
    """One receive beam of a look, as an offset from the transmit pointing (i16 mdeg each)."""

    az_off_mdeg: int
    el_off_mdeg: int


@dataclass(frozen=True, slots=True)
class PlanLook:
    """One look of a FRAME_PLAN (40 B fixed part plus 4 B per rx entry).

    `n_rx` is `len(rx)`, so the count on the wire can never disagree with the entries.
    """

    look_id: int
    task_id: int
    class_id: int
    waveform_id: int
    t_start_us: int
    dwell_us: int
    tx_az_mdeg: int
    tx_el_mdeg: int
    gate_start_m: int
    gate_end_m: int
    rx: tuple[RxEntry, ...]

    @property
    def n_rx(self) -> int:
        return len(self.rx)


@dataclass(frozen=True, slots=True)
class FramePlanBody:
    """The plan of one frame: the looks in time order. `flags` is reserved (emitted 0, DEC-029)."""

    experiment_id: int
    frame_id: int
    t_frame_us: int
    looks: tuple[PlanLook, ...]
    flags: int = 0


@dataclass(frozen=True, slots=True)
class FramePlanFragment:
    """One FRAME_PLAN datagram payload: `body.looks` are the looks of fragment `frag_idx`.

    `body.looks` is only this fragment's share, so `n_looks` on the wire is `len(body.looks)`
    (ICD-03: 21 / 21 / 8). `fragment.py` splits a whole plan and reassembles it.
    """

    body: FramePlanBody
    frag_idx: int = 0
    frag_cnt: int = 1


class AckStatus(IntEnum):
    """FRAME_ACK `status` (GT_ICD draft body)."""

    OK = 0
    REJECT = 1


class ExecStatus(IntEnum):
    """LOOK_EXECUTED `status` (GT_ICD draft body)."""

    DONE = 0
    SKIPPED = 1
    REJECTED = 2


class OpCmd(IntEnum):
    """OP_MODE `cmd` (GT_ICD draft body)."""

    START = 1
    STOP = 2
    PAUSE = 3
    RESUME = 4


@dataclass(frozen=True, slots=True)
class FrameAck:
    """0x08 board to scheduler: fragment `frag_idx` of a frame was accepted or rejected."""

    experiment_id: int
    frame_id: int
    frag_idx: int
    status: AckStatus
    reason: int


@dataclass(frozen=True, slots=True)
class LookCancel:
    """0x12 scheduler to board: cancel looks of a frame; no `look_ids` means the whole frame."""

    experiment_id: int
    frame_id: int
    look_ids: tuple[int, ...]


@dataclass(frozen=True, slots=True)
class LookExecuted:
    """0x13 board to scheduler: what became of one look."""

    look_id: int
    frame_id: int
    t_exec_us: int
    status: ExecStatus
    reason: int


@dataclass(frozen=True, slots=True)
class Detection:
    """0x0A board to scheduler: one detection of a look (`det_idx` counts within the look)."""

    look_id: int
    det_idx: int
    t_us: int
    az_mdeg: int
    el_mdeg: int
    range_m: int
    doppler_hz: int
    snr_cdb: int


@dataclass(frozen=True, slots=True)
class OpMode:
    """0x04 scheduler to board: start / stop / pause / resume the experiment at `at_us`."""

    cmd: OpCmd
    experiment_id: int
    at_us: int


@dataclass(frozen=True, slots=True)
class GpsHeartbeat:
    """0x10 board to scheduler: GPS UTC, PPS lock flag and the offset in ns."""

    gps_utc_us: int
    pps_locked: int
    offset_ns: int


IcdMessage = (
    FramePlanFragment | FrameAck | LookCancel | LookExecuted | Detection | OpMode | GpsHeartbeat
)


@dataclass(frozen=True, slots=True)
class Datagram:
    """A decoded datagram: `seq` and `timestamp_us` (the digest ignores both) and the message."""

    seq: int
    timestamp_us: int
    message: IcdMessage
