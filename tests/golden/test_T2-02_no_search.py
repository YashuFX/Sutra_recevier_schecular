"""T2-02: no search demand. Golden source: GT_CORE.md (T2-02).

T2-01 without S1 and S2: placed [F1, T1, T3, T2, C1] at 0 / 10100 / 30200 / 50300 / 70400; C1
ends 95400; nothing deferred. Exact. Without search the share does not apply.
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

from srs.domain.tier2.pack import pack_frame

pytestmark = pytest.mark.gate("T2-02")


def test_t2_02_without_search_c1_goes_last_and_ends_at_95400() -> None:
    ids = ids_of(T2_01_NAMES)  # the same ids as T2-01
    demands = t2_01_demands(["F1", "T1", "T3", "T2", "C1"])
    pack = pack_frame(FRAME_K, demands, 0, GT_T2_CONFIG)
    assert offsets_by_name(pack.placed, ids) == {
        "F1": 0,
        "T1": 10_100,
        "T3": 30_200,
        "T2": 50_300,
        "C1": 70_400,
    }
    assert pack.placed[-1].end_us == 95_400
    assert pack.deferred == ()
    assert pack.spill_out_us == 0
