"""From one frame to the next: the carry-in and aging (P04 T3 and T4, DEC-026 rule 5, DEC-027).

Pure helpers; nothing is stored here. The caller (the Tier 2 loop, P07 / P09) keeps the queue.

**Carry-in (T4).** The spill look of frame k is transmitted partly in frame k+1, so
`carry_in(k+1) = spill_out(k)`; `pack_frame` charges that part to the frame where it is radiated,
once. A frame that spilled nothing hands on 0.

**Aging (T3, DEC-027).** `next_ages(prev, demands)` takes the demands offered to the previous
frame and returns the queue for the next one: every demand that frame **deferred, for any of the
three reasons** (`NO_ROOM`, `SEARCH_SHARE`, `RX_LIMIT`: any deferral is waiting), with `age`
plus 1. A placed demand leaves the queue; a demand that was not offered (not yet due) is not in
`demands`, so it never ages. The returned order is the deferral order of the previous frame. Aging
changes only the sort rank (`promoted_class`: `age // age_promote` steps along search, cued,
track, never to confirm); the share, the spill rule and the ICD class keep the original class.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import replace

from srs.domain.tier2.errors import PackInputInvalid
from srs.domain.tier2.model import FramePack, LookDemand


def next_carry_in_us(prev: FramePack) -> int:
    """The carry-in of the frame after `prev`: the part of its spill look still to transmit."""
    return prev.spill_out_us


def next_ages(prev: FramePack, demands: Sequence[LookDemand]) -> tuple[LookDemand, ...]:
    """The deferred demands of `prev`, each one frame older, in the order they were deferred.

    `demands` is what `pack_frame` was given for `prev`. A deferral naming a look that is not in
    it is a caller defect (`PackInputInvalid`).
    """
    offered = {demand.look_id: demand for demand in demands}
    aged: list[LookDemand] = []
    for deferral in prev.deferred:
        demand = offered.get(deferral.look_id)
        if demand is None:
            raise PackInputInvalid(f"look {deferral.look_id}", "deferred but never offered")
        aged.append(replace(demand, age=demand.age + 1))
    return tuple(aged)
