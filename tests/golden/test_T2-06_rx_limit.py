"""T2-06: receive limit. Golden source: GT_CORE.md (T2-06).

21 looks of n_rx 7 (147 > `max_rx_per_frame` 140), each 1000 us: 20 placed; the 21st is deferred
`RX_LIMIT`. (`max_rx_per_frame` = beam-weight entries per frame, open question B2/B3,
configuration.) Exact.
"""

from __future__ import annotations

import pytest
from tests.golden.tier2_fixture import FRAME_K, GT_T2_CONFIG

from srs.domain.tier2.model import DeferReason, LookClass, LookDemand
from srs.domain.tier2.pack import pack_frame

pytestmark = pytest.mark.gate("T2-06")


def test_t2_06_the_21st_look_is_rx_limit() -> None:
    demands = [LookDemand(n, n, LookClass.TRACK, 1_000, FRAME_K + 2, n_rx=7) for n in range(1, 22)]
    pack = pack_frame(FRAME_K, demands, 0, GT_T2_CONFIG)
    assert [p.look_id for p in pack.placed] == list(range(1, 21))
    assert sum(p.n_rx for p in pack.placed) == 140
    assert [(d.look_id, d.reason) for d in pack.deferred] == [(21, DeferReason.RX_LIMIT)]
