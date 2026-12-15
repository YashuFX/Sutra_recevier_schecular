"""T1-03: beam budget. Golden source: GT_CORE.md (T1-03).

21 tasks, each dwell 2000 us / revisit 100000 us (occupancy 0.02), equal scores, ids 1..21; with
140 beams and 7 per object, ids 1-20 are ADMITTED (140 beams, occupancy 0.40) and id 21 WAITS
with `BEAM_LIMIT` (beams are checked before the transmit budget). Exact.
"""

from __future__ import annotations

from fractions import Fraction

import pytest
from tests.golden.tier1_fixture import GT_BUDGET, task_of

from srs.domain.tier1.capacity import admit_in_order
from srs.domain.tier1.task import WaitReason

pytestmark = pytest.mark.gate("T1-03")

DWELL_US, REVISIT_US = 2_000, 100_000


def test_t1_03_ids_1_to_20_admitted_and_21_waits_on_beam_limit() -> None:
    tasks = [task_of(task_id, DWELL_US, REVISIT_US) for task_id in range(1, 22)]
    result = admit_in_order(GT_BUDGET, tasks)
    assert [task.task_id for task in result.admitted] == list(range(1, 21))
    assert [(r.task.task_id, r.reason) for r in result.refused] == [(21, WaitReason.BEAM_LIMIT)]
    assert result.usage.rx_beams(GT_BUDGET) == 140
    assert result.usage.occupancy == Fraction(2, 5)  # 0.40 exactly
