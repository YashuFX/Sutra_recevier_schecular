"""T1-05: admission lead and order. Golden source: GT_CORE.md (T1-05).

Tasks needed at now+30 s (score 0.5), now+59 s (0.9), now+61 s (0.99) and now+700 s (1.0); horizon
600 s, admit lead 60 s. Expected: admitted in order [0.9, 0.5]; the now+61 s task is WAITING
`NOT_DUE`; the now+700 s task is not a candidate (outside the horizon). Exact. The inclusive
boundaries at 60 s and 600 s (N4) are in `tests/unit/domain/tier1/test_cycle.py`.
"""

from __future__ import annotations

import pytest
from tests.golden.tier1_fixture import GT_CONFIG, NOW_US, task_of

from srs.domain.tier1.cycle import CycleInput, plan_cycle
from srs.domain.tier1.task import Tier1Task, WaitReason
from srs.domain.time.units import US_PER_SECOND

pytestmark = pytest.mark.gate("T1-05")

DWELL_US, REVISIT_US = 2_000, 100_000


def _task(task_id: int, offset_s: int, score: float) -> Tier1Task:
    return task_of(task_id, DWELL_US, REVISIT_US, score, NOW_US + offset_s * US_PER_SECOND)


def test_t1_05_admitted_by_score_not_due_waits_and_far_task_is_not_a_candidate() -> None:
    tasks = (_task(1, 30, 0.5), _task(2, 59, 0.9), _task(3, 61, 0.99), _task(4, 700, 1.0))
    result = plan_cycle(CycleInput(GT_CONFIG, tasks), NOW_US)
    assert [t.score for t in result.admitted] == [0.9, 0.5]
    assert [t.task_id for t in result.admitted] == [2, 1]
    assert [(w.task.task_id, w.reason) for w in result.waiting] == [(3, WaitReason.NOT_DUE)]
    assert result.beyond_horizon == (4,)
    assert 4 not in {t.task_id for t in result.admitted}
    assert 4 not in {w.task.task_id for w in result.waiting}
