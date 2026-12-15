"""plan_cycle: boundaries (N4), release, expiry, held budget, reasons, determinism (P03 T3)."""

from __future__ import annotations

import random
from dataclasses import replace
from fractions import Fraction

import pytest
from hypothesis import given
from hypothesis import strategies as st
from tests.golden.tier1_fixture import GT_CONFIG, NOW_US, task_of

from srs.domain.errors import InvariantError
from srs.domain.tier1.cycle import CycleInput, plan_cycle
from srs.domain.tier1.result import Tier1Result, canonical_json, result_sha256
from srs.domain.tier1.task import Tier1Task, WaitReason
from srs.domain.time.units import US_PER_SECOND

DWELL_US, REVISIT_US = 2_000, 100_000
HORIZON_S, LEAD_S = GT_CONFIG.horizon_s, GT_CONFIG.admit_lead_s


def at(task_id: int, offset_us: int, score: float = 0.5, length_us: int = 60_000_000) -> Tier1Task:
    return task_of(task_id, DWELL_US, REVISIT_US, score, NOW_US + offset_us, length_us)


def plan(candidates: tuple[Tier1Task, ...], held: tuple[Tier1Task, ...] = ()) -> Tier1Result:
    return plan_cycle(CycleInput(GT_CONFIG, candidates, held), NOW_US)


def ids(tasks: tuple[Tier1Task, ...]) -> list[int]:
    return [task.task_id for task in tasks]


def test_admit_lead_is_inclusive_at_60_s_and_one_microsecond_later_waits() -> None:
    result = plan((at(1, LEAD_S * US_PER_SECOND), at(2, LEAD_S * US_PER_SECOND + 1)))
    assert ids(result.admitted) == [1]
    assert [(w.task.task_id, w.reason) for w in result.waiting] == [(2, WaitReason.NOT_DUE)]


def test_horizon_is_inclusive_at_600_s_and_one_microsecond_later_is_not_a_candidate() -> None:
    result = plan((at(1, HORIZON_S * US_PER_SECOND), at(2, HORIZON_S * US_PER_SECOND + 1)))
    assert [w.task.task_id for w in result.waiting] == [1]  # in the horizon, not yet due
    assert result.waiting[0].reason is WaitReason.NOT_DUE
    assert result.beyond_horizon == (2,)


def test_a_task_already_in_view_is_due_at_once() -> None:
    result = plan((at(1, -5 * US_PER_SECOND),))
    assert ids(result.admitted) == [1]


def test_end_is_inclusive_a_held_task_is_released_at_los_and_frees_its_budget() -> None:
    held = (at(1, -30 * US_PER_SECOND, length_us=30 * US_PER_SECOND),)  # ends exactly at now
    still = (at(2, -30 * US_PER_SECOND, length_us=30 * US_PER_SECOND + 1),)
    result = plan((), held + still)
    assert ids(result.released) == [1]
    assert result.usage_after.tasks == 1  # task 2 still holds its budget
    assert result.usage_after.occupancy == Fraction(DWELL_US, REVISIT_US)


def test_a_freed_budget_admits_a_task_that_was_refused_before() -> None:
    full = tuple(at(n, -US_PER_SECOND, length_us=US_PER_SECOND) for n in range(100, 120))
    full_unreleased = tuple(replace(t, end_us=NOW_US + 1) for t in full)  # 20 x 7 = 140 beams
    blocked = plan((at(1, 0),), full_unreleased)
    assert [(w.task.task_id, w.reason) for w in blocked.waiting] == [(1, WaitReason.BEAM_LIMIT)]
    freed = plan((at(1, 0),), full)  # their end <= now: all released
    assert ids(freed.admitted) == [1]
    assert ids(freed.released) == list(range(100, 120))


def test_a_candidate_that_ended_before_admission_is_expired_not_dropped() -> None:
    gone = at(1, -120 * US_PER_SECOND, length_us=60 * US_PER_SECOND)
    result = plan((gone, at(2, 0)))
    assert ids(result.expired) == [1]
    assert ids(result.admitted) == [2]


def test_held_tasks_count_against_both_budgets() -> None:
    held = tuple(task_of(n, 133_300, 1_000_000, need_us=NOW_US - 1) for n in range(50, 55))
    result = plan((at(1, 0),), held)  # 5 x 0.1333 = 0.6665 held; + 0.02 = 0.6865 fits
    assert ids(result.admitted) == [1]
    heavy = task_of(2, 133_300, 1_000_000)
    refused = plan((heavy,), held)
    assert [(w.task.task_id, w.reason) for w in refused.waiting] == [(2, WaitReason.TX_BUDGET)]


def test_a_smaller_later_task_is_admitted_after_a_tx_budget_refusal() -> None:
    """N2 through plan_cycle: the walk continues after a refusal; the big task keeps waiting."""
    held = tuple(task_of(n, 133_300, 1_000_000, need_us=NOW_US - 1) for n in range(50, 55))
    big = task_of(1, 133_300, 1_000_000, score=0.9)  # 0.6665 + 0.1333 > 0.70
    small = task_of(2, 20_000, 1_000_000, score=0.5)  # 0.6665 + 0.02 <= 0.70
    result = plan((big, small), held)
    assert ids(result.admitted) == [2]
    assert [(w.task.task_id, w.reason) for w in result.waiting] == [(1, WaitReason.TX_BUDGET)]


def test_every_candidate_is_in_exactly_one_group() -> None:
    cands = (
        at(1, 0),
        at(2, 120 * US_PER_SECOND),
        at(3, 900 * US_PER_SECOND),
        at(4, -90 * US_PER_SECOND, length_us=30 * US_PER_SECOND),
    )
    result = plan(cands)
    seen = (
        ids(result.admitted)
        + [w.task.task_id for w in result.waiting]
        + list(result.beyond_horizon)
        + ids(result.expired)
    )
    assert sorted(seen) == [1, 2, 3, 4]


def test_waiting_is_in_rank_order_with_ties_by_id() -> None:
    result = plan(
        (at(5, 120 * US_PER_SECOND, 0.3), at(3, 90 * US_PER_SECOND, 0.3), at(9, 70_000_000, 0.8))
    )
    assert [w.task.task_id for w in result.waiting] == [9, 3, 5]


def test_duplicate_ids_over_held_and_candidates_are_refused() -> None:
    with pytest.raises(InvariantError):
        plan((at(1, 0),), (at(1, -US_PER_SECOND),))


def test_the_result_does_not_depend_on_the_order_of_the_inputs() -> None:
    cands = [at(n, (n % 7) * 20 * US_PER_SECOND, (n % 5) / 5) for n in range(1, 30)]
    expected = result_sha256(plan(tuple(cands)))
    for seed in range(5):
        random.Random(seed).shuffle(cands)  # noqa: S311 -- seeded shuffle, not security
        assert result_sha256(plan(tuple(cands))) == expected


@given(
    st.lists(
        st.tuples(st.integers(-100, 800), st.integers(0, 10), st.integers(1, 90)),
        max_size=40,
        unique_by=lambda row: row,
    ),
    st.randoms(use_true_random=False),
)
def test_property_same_inputs_same_bytes_and_budgets_hold(
    rows: list[tuple[int, int, int]], rng: random.Random
) -> None:
    cands = [
        at(i + 1, offset * US_PER_SECOND, score / 10, length * US_PER_SECOND)
        for i, (offset, score, length) in enumerate(rows)
    ]
    first = plan(tuple(cands))
    rng.shuffle(cands)
    second = plan(tuple(cands))
    assert canonical_json(first) == canonical_json(second)
    budget = GT_CONFIG.budget
    assert first.usage_after.rx_beams(budget) <= budget.rx_beams_total
    assert first.usage_after.occupancy <= budget.tx_occupancy_cap
    assert len(first.admitted) + len(first.waiting) + len(first.beyond_horizon) + len(
        first.expired
    ) == len(cands)


def test_canonical_json_is_sorted_compact_and_uses_exact_occupancy_text() -> None:
    text = canonical_json(plan((at(1, 0, 0.1 + 0.2),)))
    assert " " not in text
    assert '"occupancy":"1/50"' in text
    assert '"score":0.30000000000000004' in text  # repr float, not rounded
    assert text.index('"admitted"') < text.index('"beyond_horizon"') < text.index('"waiting"')
