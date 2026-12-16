"""Capacity budgets and the admission walk (P03 T2, N1, N2, N8; GT T1-03 / T1-04 are golden)."""

from __future__ import annotations

from fractions import Fraction

import pytest
from tests.golden.tier1_fixture import GT_BUDGET, task_of

from srs.domain.errors import InvariantError
from srs.domain.tier1.capacity import (
    EMPTY_USAGE,
    Budget,
    Usage,
    admit_in_order,
    cap_from_decimal,
    occupancy,
    try_admit,
    usage_of,
)
from srs.domain.tier1.task import Tier1Task, WaitReason, rank_key

REVISIT_US = 1_000_000
TENTH_US = 100_000  # occupancy 0.1 of a 1 s revisit


def ids(tasks: tuple[Tier1Task, ...]) -> list[int]:
    return [task.task_id for task in tasks]


def test_seven_tasks_of_exactly_a_tenth_fit_the_cap_and_the_eighth_does_not() -> None:
    """N1: float sums give 0.7000000000000001 > 0.70 and would refuse the 7th."""
    assert sum([0.1] * 7) > 0.70  # the float trap this test exists for
    tasks = [task_of(n, TENTH_US, REVISIT_US) for n in range(1, 9)]
    result = admit_in_order(GT_BUDGET, tasks)
    assert ids(result.admitted) == [1, 2, 3, 4, 5, 6, 7]
    assert result.usage.occupancy == Fraction(7, 10)
    assert [(r.task.task_id, r.reason) for r in result.refused] == [(8, WaitReason.TX_BUDGET)]


def test_a_smaller_task_after_a_refusal_is_still_admitted() -> None:
    """N2: the walk continues after a TX_BUDGET refusal (starvation of the big task accepted)."""
    big = task_of(1, 600_000, REVISIT_US, score=0.9)  # 0.60
    too_big = task_of(2, 200_000, REVISIT_US, score=0.8)  # 0.60 + 0.20 > 0.70: refused
    small = task_of(3, 50_000, REVISIT_US, score=0.1)  # 0.65 fits
    result = admit_in_order(GT_BUDGET, [big, too_big, small])
    assert ids(result.admitted) == [1, 3]
    assert [(r.task.task_id, r.reason) for r in result.refused] == [(2, WaitReason.TX_BUDGET)]


def test_beams_are_checked_before_the_transmit_budget() -> None:
    """A task over both limits reports BEAM_LIMIT."""
    full = Usage(20, Fraction(69, 100))
    assert try_admit(GT_BUDGET, full, task_of(1, 500_000, REVISIT_US)) is WaitReason.BEAM_LIMIT


def test_try_admit_returns_the_new_usage() -> None:
    after = try_admit(GT_BUDGET, EMPTY_USAGE, task_of(1, TENTH_US, REVISIT_US))
    assert after == Usage(1, Fraction(1, 10))


def test_held_tasks_count_against_both_budgets() -> None:
    held = usage_of([task_of(n, 300_000, REVISIT_US) for n in (101, 102)])  # 0.60, 14 beams
    assert held == Usage(2, Fraction(3, 5))
    assert held.rx_beams(GT_BUDGET) == 14
    result = admit_in_order(
        GT_BUDGET,
        [task_of(1, TENTH_US, REVISIT_US, score=0.9), task_of(2, TENTH_US, REVISIT_US)],
        held,
    )
    assert ids(result.admitted) == [1]
    assert [r.reason for r in result.refused] == [WaitReason.TX_BUDGET]
    assert result.usage == Usage(3, Fraction(7, 10))


def test_ranking_is_by_score_then_task_id_whatever_the_input_order() -> None:
    tasks = [
        task_of(5, TENTH_US, REVISIT_US, score=0.5),
        task_of(2, TENTH_US, REVISIT_US, score=0.9),
        task_of(3, TENTH_US, REVISIT_US, score=0.5),
        task_of(1, TENTH_US, REVISIT_US, score=0.5),
    ]
    assert [t.task_id for t in sorted(tasks, key=rank_key)] == [2, 1, 3, 5]
    for order in (tasks[::-1], [tasks[2], tasks[0], tasks[3], tasks[1]]):
        assert admit_in_order(GT_BUDGET, order) == admit_in_order(GT_BUDGET, tasks)


def test_a_duplicate_task_id_is_refused() -> None:
    with pytest.raises(InvariantError):
        admit_in_order(GT_BUDGET, [task_of(1, TENTH_US, REVISIT_US), task_of(1, TENTH_US, 5)])


def test_occupancy_is_exact() -> None:
    assert occupancy(task_of(1, 133_300, REVISIT_US)) == Fraction(1333, 10_000)


def test_an_empty_walk_changes_nothing() -> None:
    result = admit_in_order(GT_BUDGET, [])
    assert (result.admitted, result.refused, result.usage) == ((), (), EMPTY_USAGE)


def test_the_budget_is_configuration_not_a_constant() -> None:
    """A different budget gives a different outcome: nothing in capacity.py is hard-coded."""
    small = Budget(14, 7, cap_from_decimal("0.25"))
    result = admit_in_order(small, [task_of(n, TENTH_US, REVISIT_US) for n in range(1, 5)])
    assert ids(result.admitted) == [1, 2]
    assert {r.reason for r in result.refused} == {WaitReason.BEAM_LIMIT}


@pytest.mark.parametrize(
    "change",
    [{"score": float("nan")}, {"dwell_us": 0}, {"revisit_us": 0}, {"end_us": -1}],
)
def test_a_malformed_task_is_refused(change: dict[str, float]) -> None:
    fields = {
        "task_id": 1,
        "score": 0.5,
        "need_us": 10,
        "end_us": 20,
        "dwell_us": 1,
        "revisit_us": 2,
    }
    with pytest.raises(InvariantError):
        Tier1Task(**{**fields, **change})  # type: ignore[arg-type]  # the dict is the point


def test_a_dwell_above_the_revisit_is_refused_not_hidden_as_a_tx_budget_wait() -> None:
    """P04 D9: occupancy 1.0001 is not executable; equal dwell and revisit (occupancy 1) is."""
    with pytest.raises(InvariantError, match="revisit_us"):
        Tier1Task(1, 0.5, 10, 20, dwell_us=REVISIT_US + 1, revisit_us=REVISIT_US)
    assert Tier1Task(1, 0.5, 10, 20, REVISIT_US, REVISIT_US).dwell_us == REVISIT_US
