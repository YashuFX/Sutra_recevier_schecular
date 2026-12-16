"""Search-look sizing: the class and the pulse count of a look that never spills (P05 D3, D14).

New code (nothing to port). A search look is filler (DEC-026 rule 2): it never spills, never takes
the spill slot and must end before `F - g`, so a look larger than `F - g` can never be placed and
`pack_frame` refuses the whole frame. With the default table and 10 pulses every class from
1500 km up gives 100 070 us or more, so the pulse count is **derived**, not configured alone:

    n_pulses = min(search_pulses, floor(budget / pri_us)),   budget = F - g (99 900 us)

and a look that cannot reach `search_min_pulses` is refused with a reason, never shortened to 0.

`r_far_m` is the **far edge of the gate** (DEC-023a): the class is `select_waveform(r_far_m)`,
called directly. Calling `selection_range_m` here would add the gate half-length a second time
and move a 1 240 km far edge into the 1500 km class (PRI 10 007, 9 pulses) instead of the 1250 km
class (PRI 8 340, 11 pulses). A search look's gate is its raster range extent, not +-20 km
(`search_gate_m`); for every look `gate_end_m <= r_max_m` of its class and `gate_start_m >=` the
blind range (`waveform.check_gate`).

Physics numbers (P04 PHASE-CHECK PC-P2, recomputed): class 2020 km PRI 13 476 us gives at most 7
pulses in 99 900 us (dwell 94 332 us); 1000 km PRI 6 672 us gives 14. Beside a full non-search
share only `F - 2 g - C` = 19 800 us is left: 1 pulse at 2020 km, 2 at 1000 km, 5 at 500 km
(pass that as `budget_us`). Which of the two sizes the P08 raster uses is a P08 choice (PC-P2c);
multi-frame non-coherent search is a design option, not built here.

ASSUMPTIONs (configuration `SRS_SEARCH_*`, `ARCHITECTURE` section 8): `search_pulses` 10 (the
candidate pulse count, DEC-023) and `search_min_pulses` 1; Physics confirms at P05 REVIEW.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from enum import Enum

from srs.domain.errors import InvariantError
from srs.domain.orbit.waveform import (
    WaveformTable,
    check_gate,
    dwell_us,
    select_waveform,
    waveform_of,
)


class SearchRefusal(Enum):
    """Why no search look is built for a far gate edge; the look is not sized, never half sized."""

    SEARCH_DWELL_TOO_LONG = "SEARCH_DWELL_TOO_LONG"  # fewer than `search_min_pulses` fit


@dataclass(frozen=True, slots=True)
class SearchConfig:
    """Frame length, guard and the search pulse counts; frozen and validated at construction."""

    frame_us: int
    switch_guard_us: int
    search_pulses: int
    search_min_pulses: int

    def __post_init__(self) -> None:
        if self.frame_us <= 0 or not 0 <= self.switch_guard_us < self.frame_us:
            raise InvariantError("switch_guard_us", "must be in 0..frame_us - 1")
        if self.search_min_pulses < 1:
            raise InvariantError("search_min_pulses", "must be >= 1")
        if self.search_pulses < self.search_min_pulses:
            raise InvariantError("search_pulses", "must be >= search_min_pulses")

    @property
    def max_dwell_us(self) -> int:
        """F - g: the longest search dwell that ends inside its frame (DEC-026 rule 2)."""
        return self.frame_us - self.switch_guard_us


@dataclass(frozen=True, slots=True)
class SearchLook:
    """The class and pulse train of a search look: `dwell_us` = `n_pulses` x PRI of the class."""

    waveform_id: int
    n_pulses: int
    dwell_us: int


def search_look(
    r_far_m: float,
    table: WaveformTable,
    cfg: SearchConfig,
    *,
    budget_us: int | None = None,
) -> SearchLook | SearchRefusal:
    """The search look whose class holds the far gate edge `r_far_m` (metres), or a refusal.

    `budget_us` is the dwell the look may take (default `cfg.max_dwell_us`, F - g).
    """
    if not (math.isfinite(r_far_m) and r_far_m > 0.0):
        raise InvariantError("r_far_m", f"must be a positive number, got {r_far_m!r}")
    waveform_id = select_waveform(r_far_m, table)  # the far edge itself: no half-length added
    pri_us = waveform_of(waveform_id, table).pri_us
    limit_us = cfg.max_dwell_us if budget_us is None else budget_us
    n_pulses = min(cfg.search_pulses, limit_us // pri_us)
    if n_pulses < cfg.search_min_pulses:
        return SearchRefusal.SEARCH_DWELL_TOO_LONG
    return SearchLook(waveform_id, n_pulses, dwell_us(waveform_id, n_pulses, table))


def search_gate_m(
    r_near_m: float, r_far_m: float, waveform_id: int, table: WaveformTable
) -> tuple[int, int]:
    """The gate of a search look: its raster range extent, widened outward to whole metres.

    Both invariants of `waveform.check_gate` hold or a typed error says which one does not.
    """
    if not 0.0 <= r_near_m <= r_far_m:
        raise InvariantError("r_near_m", f"must be in 0..r_far_m, got {r_near_m!r}")
    gate_start_m, gate_end_m = math.floor(r_near_m), math.ceil(r_far_m)
    check_gate(waveform_id, gate_start_m, gate_end_m, table)
    return gate_start_m, gate_end_m
