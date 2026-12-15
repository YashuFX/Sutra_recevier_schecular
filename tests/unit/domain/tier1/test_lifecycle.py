"""Task lifecycle table (P03 T4): every (state, state) pair is checked."""

from __future__ import annotations

import itertools

import pytest

from srs.domain.tier1.lifecycle import (
    BUDGET_HOLDING,
    LEGAL_MOVES,
    TaskState,
    TaskTransitionError,
    is_terminal,
    state_at_end,
    transition,
)

S = TaskState
LEGAL = {
    (S.WAITING, S.ADMITTED),
    (S.WAITING, S.EXPIRED),
    (S.WAITING, S.DROPPED),
    (S.ADMITTED, S.ACTIVE),
    (S.ADMITTED, S.EXPIRED),
    (S.ADMITTED, S.DROPPED),
    (S.ACTIVE, S.DONE),
    (S.ACTIVE, S.DROPPED),
}


@pytest.mark.parametrize(("current", "target"), list(itertools.product(S, S)))
def test_every_pair_is_legal_or_raises(current: TaskState, target: TaskState) -> None:
    if (current, target) in LEGAL:
        assert transition(current, target) is target
    else:
        with pytest.raises(TaskTransitionError) as caught:
            transition(current, target)
        assert (caught.value.current, caught.value.target) == (current, target)


def test_terminal_states_have_no_exit_and_only_admitted_and_active_hold_budget() -> None:
    assert {s for s in S if is_terminal(s)} == {S.DONE, S.EXPIRED, S.DROPPED}
    assert {S.ADMITTED, S.ACTIVE} == BUDGET_HOLDING
    assert {(a, b) for a, targets in LEGAL_MOVES.items() for b in targets} == LEGAL


def test_a_task_can_not_go_back_to_waiting_or_skip_admission() -> None:
    for current in (S.ADMITTED, S.ACTIVE):
        with pytest.raises(TaskTransitionError):
            transition(current, S.WAITING)
    with pytest.raises(TaskTransitionError):
        transition(S.WAITING, S.ACTIVE)


def test_state_at_end_follows_the_release_rule() -> None:
    assert state_at_end(S.WAITING) is S.EXPIRED
    assert state_at_end(S.ADMITTED) is S.EXPIRED
    assert state_at_end(S.ACTIVE) is S.DONE
    for terminal in (S.DONE, S.EXPIRED, S.DROPPED):
        assert state_at_end(terminal) is terminal
    for current in S:
        target = state_at_end(current)
        assert target is current or transition(current, target) is target
