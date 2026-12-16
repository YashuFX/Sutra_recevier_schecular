"""T2-01: packing order. Golden source: GT_CORE.md (T2-01).

Frame k, carry_in 0: F1 confirm 10000 k+2, T1 track 20000 k+2, T3 track 20000 k+3, T2 track 20000
k+4, C1 cued 25000 k+2, S1 search 20000, S2 search 20000. Placed [F1, T1, T3, T2, S1] at offsets
0 / 10100 / 30200 / 50300 / 70400; deferred C1 `SEARCH_SHARE` (70000 + 25000 > 80000) and S2
`NO_ROOM` (90500 + 20000 > 100000, the same verdict as DEC-026's 110500 > 99900); spill_out 0.
Exact. The walk is skip-and-continue: S1 is placed after C1 was deferred.
"""

from __future__ import annotations

import pytest
from tests.golden.tier2_fixture import (
    FRAME_K,
    GT_T2_CONFIG,
    T2_01_NAMES,
    ids_of,
    offsets_by_name,
    t2_01_demands,
)

from srs.domain.tier2.model import DeferReason
from srs.domain.tier2.pack import pack_frame

pytestmark = pytest.mark.gate("T2-01")


def test_t2_01_packing_order_offsets_deferrals_and_no_spill() -> None:
    ids = ids_of(T2_01_NAMES)
    pack = pack_frame(FRAME_K, t2_01_demands(), 0, GT_T2_CONFIG)
    assert offsets_by_name(pack.placed, ids) == {
        "F1": 0,
        "T1": 10_100,
        "T3": 30_200,
        "T2": 50_300,
        "S1": 70_400,
    }
    assert [p.look_id for p in pack.placed] == [ids[n] for n in ("F1", "T1", "T3", "T2", "S1")]
    assert [(d.look_id, d.reason) for d in pack.deferred] == [
        (ids["C1"], DeferReason.SEARCH_SHARE),
        (ids["S2"], DeferReason.NO_ROOM),
    ]
    assert pack.spill_out_us == 0
    assert pack.carry_in_us == 0
