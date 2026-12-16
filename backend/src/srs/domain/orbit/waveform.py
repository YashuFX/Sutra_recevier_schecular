"""The waveform table and the one dwell function of Tier 1 and Tier 2 (P04 D1 + D6, DEC-023).

New code (nothing to port: Sutra and Samay have no waveform classes). The ICD look carries a
`waveform_id`, not a PRI (GT_ICD), so a look's dwell is table driven:

1. `selection_range_m` is the larger of the range at the look's start and end plus the gate
   half-length (ICD-02: the gate is +-20 km around the predicted range, N-B2);
2. `select_waveform` returns the smallest class whose window holds that range;
3. `dwell_us(waveform_id, n_pulses, table) = n_pulses x table[waveform_id].pri_us` (DEC-023).

Tier 1 charges a task and Tier 2 places its look with **this one function**, so the two budgets
cannot disagree (P04 D6, N-B4). It lives in `domain.orbit`, never in `domain.tier2`
(`a1-tier1-isolated`).

PRI of a class (P-N4): `ceil(2 R_max / c) + tau + t_recovery`, in whole microseconds, so the last
echo of the farthest target of the class returns, the transmitter has stopped and the receiver has
recovered before the next pulse. The pulse width `tau` covers the sub-microsecond rounding margin
of the ceiling and the tropospheric excess path (about 0.09 us two-way at 10 deg elevation; D8).
Targets nearer than `c (tau + t_rec) / 2` are eclipsed: `check_gate_start` refuses such a gate;
`check_gate_end` refuses one that ends beyond the class window (P05 D14, DEC-029 rule 3).

ASSUMPTIONs (all configuration, open hardware question Q-board; `Settings.waveform_table`):
the class limits (250 km steps plus a top class that holds the 2000 km fence edge plus the gate
half-length), tau and t_recovery (0: the board has not given them, so the default PRI equals the
DEC-023 echo-delay PRI), and the duty limit `max_duty` (a placeholder until the board answers).
One class per microsecond of range is not a board capability; classes are what a real PRI set
looks like. Class granularity costs capacity (P3-N14): the finer the table, the less Tier 1
over-charges.
"""

from __future__ import annotations

import itertools
import math
from collections.abc import Sequence
from dataclasses import dataclass

from srs.domain.orbit.errors import (
    GateBeyondClass,
    GateInBlindRange,
    RangeBeyondTable,
    UnknownWaveform,
    WaveformTableInvalid,
)
from srs.domain.orbit.radar import ROUND_TRIP_FACTOR, SPEED_OF_LIGHT_MPS, echo_delay_whole_us
from srs.domain.time.units import US_PER_SECOND

MAX_WAVEFORM_ID = 65_535  # `waveform_id u16` of the ICD look (GT_ICD)


def required_pri_us(r_max_m: float, pulse_width_us: int, recovery_us: int) -> int:
    """The shortest PRI that holds the echo of `r_max_m`: ceil(2 R / c) + tau + t_recovery."""
    return echo_delay_whole_us(r_max_m) + pulse_width_us + recovery_us


@dataclass(frozen=True, slots=True)
class WaveformClass:
    """One range class: a PRI, its pulse width and receiver recovery time (all whole us)."""

    waveform_id: int
    r_max_m: float
    pri_us: int
    pulse_width_us: int
    recovery_us: int

    def __post_init__(self) -> None:
        if not 0 < self.waveform_id <= MAX_WAVEFORM_ID:
            raise WaveformTableInvalid("waveform_id", f"must be in 1..{MAX_WAVEFORM_ID}")
        if not (math.isfinite(self.r_max_m) and self.r_max_m > 0.0):
            raise WaveformTableInvalid("r_max_m", f"must be a positive number, got {self.r_max_m}")
        if self.pulse_width_us < 0 or self.recovery_us < 0:
            raise WaveformTableInvalid("pulse_width_us", "pulse width and recovery must be >= 0")
        floor_us = required_pri_us(self.r_max_m, self.pulse_width_us, self.recovery_us)
        if self.pri_us < floor_us:
            raise WaveformTableInvalid(
                "pri_us", f"{self.pri_us} us is below ceil(2R/c) + tau + t_rec = {floor_us} us"
            )

    @property
    def blind_range_m(self) -> float:
        """c (tau + t_recovery) / 2: nearer targets are eclipsed by the transmit pulse."""
        total_us = self.pulse_width_us + self.recovery_us
        return SPEED_OF_LIGHT_MPS * total_us / (ROUND_TRIP_FACTOR * US_PER_SECOND)

    @property
    def duty(self) -> float:
        return self.pulse_width_us / self.pri_us


@dataclass(frozen=True, slots=True)
class WaveformTable:
    """The classes in ascending range, the gate half-length and the duty limit (all validated)."""

    classes: tuple[WaveformClass, ...]
    gate_half_length_m: float
    max_duty: float

    def __post_init__(self) -> None:
        if not self.classes:
            raise WaveformTableInvalid("classes", "the table holds no class")
        if not (math.isfinite(self.gate_half_length_m) and self.gate_half_length_m >= 0.0):
            raise WaveformTableInvalid("gate_half_length_m", "must be a number >= 0")
        if not 0.0 < self.max_duty <= 1.0:
            raise WaveformTableInvalid("max_duty", "must be in (0, 1]")
        self._check_classes()

    def _check_classes(self) -> None:
        ids = [entry.waveform_id for entry in self.classes]
        if len(set(ids)) != len(ids):
            raise WaveformTableInvalid("waveform_id", "an id is used twice")
        ranges = [entry.r_max_m for entry in self.classes]
        if any(later <= earlier for earlier, later in itertools.pairwise(ranges)):
            raise WaveformTableInvalid("r_max_m", "classes must be in strictly rising range")
        for entry in self.classes:
            if entry.duty > self.max_duty:
                raise WaveformTableInvalid(
                    "pulse_width_us",
                    f"class {entry.waveform_id}: tau/PRI {entry.duty:.4f} exceeds {self.max_duty}",
                )

    @property
    def r_max_m(self) -> float:
        """The reach of the top class."""
        return self.classes[-1].r_max_m


def table_from_limits(
    range_limits_m: Sequence[float],
    gate_half_length_m: float,
    pulse_width_us: int,
    recovery_us: int,
    max_duty: float,
) -> WaveformTable:
    """The default table: one class per range limit, ids 1..n, PRI = `required_pri_us` (P04 D1)."""
    classes = tuple(
        WaveformClass(
            waveform_id=index,
            r_max_m=limit_m,
            pri_us=required_pri_us(limit_m, pulse_width_us, recovery_us),
            pulse_width_us=pulse_width_us,
            recovery_us=recovery_us,
        )
        for index, limit_m in enumerate(range_limits_m, start=1)
    )
    return WaveformTable(classes, gate_half_length_m, max_duty)


def selection_range_m(range_start_m: float, range_end_m: float, table: WaveformTable) -> float:
    """R_sel = max(R(t_start), R(t_end)) + gate half-length (N-B2): what the class must hold."""
    return max(range_start_m, range_end_m) + table.gate_half_length_m


def select_waveform(selection_range: float, table: WaveformTable) -> int:
    """`waveform_id` of the smallest class whose window holds `selection_range` (metres)."""
    for entry in table.classes:
        if selection_range <= entry.r_max_m:
            return entry.waveform_id
    raise RangeBeyondTable(selection_range, table.r_max_m)


def waveform_of(waveform_id: int, table: WaveformTable) -> WaveformClass:
    for entry in table.classes:
        if entry.waveform_id == waveform_id:
            return entry
    raise UnknownWaveform(waveform_id)


def dwell_us(waveform_id: int, n_pulses: int, table: WaveformTable) -> int:
    """n_pulses x PRI of the class (DEC-023): the dwell Tier 1 charges and Tier 2 places."""
    if n_pulses <= 0:
        raise WaveformTableInvalid("n_pulses", f"must be > 0, got {n_pulses}")
    return n_pulses * waveform_of(waveform_id, table).pri_us


def look_waveform(
    range_start_m: float, range_end_m: float, n_pulses: int, table: WaveformTable
) -> tuple[int, int]:
    """(`waveform_id`, `dwell_us`) of a look from the ranges at its start and end.

    The one entry point a look builder (P05 / P07) and Tier 1's task charge both call (D6).
    """
    waveform_id = select_waveform(selection_range_m(range_start_m, range_end_m, table), table)
    return waveform_id, dwell_us(waveform_id, n_pulses, table)


def largest_dwell_us(n_pulses: int, table: WaveformTable) -> int:
    """The dwell of the top class: the value the DEC-026 rule-7 start-up check compares."""
    return dwell_us(table.classes[-1].waveform_id, n_pulses, table)


def check_gate_start(waveform_id: int, gate_start_m: float, table: WaveformTable) -> None:
    """Refuse a gate that opens inside the blind range of the class (N-B3, P-N4)."""
    blind_m = waveform_of(waveform_id, table).blind_range_m
    if gate_start_m < blind_m:
        raise GateInBlindRange(gate_start_m, blind_m)


def check_gate_end(waveform_id: int, gate_end_m: float, table: WaveformTable) -> None:
    """Refuse a gate that ends beyond the class window `r_max_m` (PC-P3b, DEC-029 rule 3).

    The PRI of a class holds the echo of `r_max_m` and no more: a gate end past it would receive
    the next pulse's echo. This is the DEC-023a rule checked where the gate is made.
    """
    r_max_m = waveform_of(waveform_id, table).r_max_m
    if gate_end_m > r_max_m:
        raise GateBeyondClass(gate_end_m, r_max_m)


def check_gate(
    waveform_id: int, gate_start_m: float, gate_end_m: float, table: WaveformTable
) -> None:
    """Both gate invariants of every look: start >= blind range, end <= class `r_max_m`."""
    check_gate_start(waveform_id, gate_start_m, table)
    check_gate_end(waveform_id, gate_end_m, table)
