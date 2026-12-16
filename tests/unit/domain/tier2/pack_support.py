"""Shared builders for the `pack_frame` unit tests (P04): demands, readers and the generators.

Test support only; the tests that use it are `test_pack.py` (DEC-026), `test_pack_boundaries.py`
(the exact boundaries) and `test_pack_guard.py` (the DEC-027a no-starvation guard).
"""

from __future__ import annotations

from hypothesis import strategies as st
from tests.golden.tier2_fixture import GT_T2_CONFIG

from srs.domain.tier2.config import Tier2Config
from srs.domain.tier2.model import DeferReason, FramePack, LookClass, LookDemand

CFG = GT_T2_CONFIG
F, G, C = 100_000, 100, 80_000
LONG_US = 133_430  # 10 x PRI 13343: the 2000 km class (DEC-023)


def demand(
    look_id: int,
    cls: LookClass,
    dwell_us: int,
    deadline: int | None = 5,
    n_rx: int = 1,
    age: int = 0,
) -> LookDemand:
    return LookDemand(look_id, look_id, cls, dwell_us, deadline, n_rx, age)


def track(look_id: int, dwell_us: int, deadline: int | None = 5, **kw: int) -> LookDemand:
    return demand(look_id, LookClass.TRACK, dwell_us, deadline, **kw)


def search(look_id: int, dwell_us: int) -> LookDemand:
    return demand(look_id, LookClass.SEARCH, dwell_us, None)


def offsets(pack: FramePack) -> dict[int, int]:
    return {p.look_id: p.offset_us for p in pack.placed}


def reasons(pack: FramePack) -> dict[int, DeferReason]:
    return {d.look_id: d.reason for d in pack.deferred}


def in_frame_non_search_us(pack: FramePack, config: Tier2Config = CFG) -> int:
    """Rule 1: the carry-in plus the in-frame part of every non-search look."""
    inside = sum(
        min(p.end_us, config.frame_us) - p.offset_us
        for p in pack.placed
        if p.cls is not LookClass.SEARCH
    )
    return pack.carry_in_us + inside


demand_strategy = st.builds(
    LookDemand,
    look_id=st.integers(min_value=1, max_value=10_000),
    task_id=st.integers(min_value=1, max_value=10_000),
    cls=st.sampled_from(list(LookClass)),
    dwell_us=st.integers(min_value=1_000, max_value=159_000),
    deadline_frame=st.one_of(st.none(), st.integers(min_value=1, max_value=50)),
    n_rx=st.integers(min_value=0, max_value=20),
    age=st.integers(min_value=0, max_value=12),
)


def valid(demands: list[LookDemand]) -> list[LookDemand]:
    """Unique ids and dwells the placeable limit allows (the generator may break either)."""
    seen: dict[int, LookDemand] = {d.look_id: d for d in demands}
    return [
        d
        for d in seen.values()
        if (d.dwell_us <= F - G if d.cls is LookClass.SEARCH else d.dwell_us + G <= 2 * C)
    ]
