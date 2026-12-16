"""T2-05: one spill per frame. Golden source: GT_CORE.md (T2-05).

Frame k: track looks A, B, C of 60000 us each (same deadline, ids A<B<C). A at 0; B at 60100
(ends 120100: the last look, spill_out 20100); C deferred `NO_ROOM` (nothing is placed after a
spilling look). Exact. No search demand.
"""

from __future__ import annotations

import pytest
from tests.golden.tier2_fixture import FRAME_K, GT_T2_CONFIG, ids_of, look

from srs.domain.tier2.model import DeferReason, LookClass
from srs.domain.tier2.pack import pack_frame

pytestmark = pytest.mark.gate("T2-05")

IDS = ids_of(["A", "B", "C"])


def test_t2_05_b_spills_and_c_is_no_room() -> None:
    demands = [look(IDS, n, LookClass.TRACK, 60_000, FRAME_K + 2) for n in ("A", "B", "C")]
    pack = pack_frame(FRAME_K, demands, 0, GT_T2_CONFIG)
    assert [(p.look_id, p.offset_us) for p in pack.placed] == [(IDS["A"], 0), (IDS["B"], 60_100)]
    assert pack.placed[-1].end_us == 120_100
    assert pack.spill_out_us == 20_100
    assert [(d.look_id, d.reason) for d in pack.deferred] == [(IDS["C"], DeferReason.NO_ROOM)]
