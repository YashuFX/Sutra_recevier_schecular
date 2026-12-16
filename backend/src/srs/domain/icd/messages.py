"""ICD v3 message values: the FRAME_PLAN body (P05 S1; the other types arrive in S2).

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
