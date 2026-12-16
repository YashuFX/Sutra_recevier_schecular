"""T2-04: spill. Golden source: GT_CORE.md (T2-04).

Frame k: L1 track 133300 us at offset 0. Placed at 0; spill_out = 33300; frame k+1 carry_in 33300:
the first look starts at 33400; the remaining budget = 66600. Exact. 133300 us is a given input
dwell, not derived from range (DEC-023); no search demand, so the share does not apply.
"""

from __future__ import annotations

import pytest
from tests.golden.tier2_fixture import FRAME_K, GT_T2_CONFIG, ids_of, look

from srs.domain.tier2.model import LookClass
from srs.domain.tier2.pack import pack_frame, remaining_budget_us

pytestmark = pytest.mark.gate("T2-04")

IDS = ids_of(["L1", "M1"])


def test_t2_04_spill_out_carry_in_first_offset_and_remaining_budget() -> None:
    frame_k = pack_frame(
        FRAME_K, [look(IDS, "L1", LookClass.TRACK, 133_300, FRAME_K + 2)], 0, GT_T2_CONFIG
    )
    assert [(p.offset_us, p.dwell_us) for p in frame_k.placed] == [(0, 133_300)]
    assert frame_k.spill_out_us == 33_300
    assert frame_k.deferred == ()

    next_look = look(IDS, "M1", LookClass.TRACK, 10_000, FRAME_K + 3)
    frame_k1 = pack_frame(FRAME_K + 1, [next_look], frame_k.spill_out_us, GT_T2_CONFIG)
    assert frame_k1.carry_in_us == 33_300
    assert [p.offset_us for p in frame_k1.placed] == [33_400]
    assert remaining_budget_us(frame_k.spill_out_us, GT_T2_CONFIG) == 66_600
