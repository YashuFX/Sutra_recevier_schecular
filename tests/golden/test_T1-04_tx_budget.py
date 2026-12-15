"""T1-04: transmit budget. Golden source: GT_CORE.md (T1-04).

6 tasks, dwell 133300 us / revisit 1000000 us (occupancy 0.1333), ids 1..6: ids 1-5 are ADMITTED
(sum 0.6665) and id 6 WAITS with `TX_BUDGET` (0.7998 > 0.70); beams 42 <= 140. Exact. 133300 us
is a given input dwell, not derived from range (DEC-023): no conflict.
"""

from __future__ import annotations

from fractions import Fraction

import pytest
from tests.golden.tier1_fixture import GT_BUDGET, task_of

from srs.domain.tier1.capacity import admit_in_order, occupancy
from srs.domain.tier1.task import WaitReason

pytestmark = pytest.mark.gate("T1-04")

DWELL_US, REVISIT_US = 133_300, 1_000_000


def test_t1_04_ids_1_to_5_admitted_and_6_waits_on_tx_budget() -> None:
    tasks = [task_of(task_id, DWELL_US, REVISIT_US) for task_id in range(1, 7)]
    result = admit_in_order(GT_BUDGET, tasks)
    assert [task.task_id for task in result.admitted] == [1, 2, 3, 4, 5]
    assert [(r.task.task_id, r.reason) for r in result.refused] == [(6, WaitReason.TX_BUDGET)]
    assert result.usage.occupancy == Fraction("0.6665")
    assert occupancy(tasks[0]) == Fraction("0.1333")
    assert result.usage.occupancy + occupancy(tasks[5]) == Fraction("0.7998")
    assert result.usage.rx_beams(GT_BUDGET) == 35  # 5 admitted x 7
    assert (result.usage.tasks + 1) * GT_BUDGET.rx_beams_per_object == 42  # with the 6th: 42 <= 140
