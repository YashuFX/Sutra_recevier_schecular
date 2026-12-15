"""Task lifecycle: WAITING -> ADMITTED -> ACTIVE -> DONE / EXPIRED / DROPPED (P03 T4).

Domain rules only: which moves are legal and which states hold budget. The conditional
`UPDATE ... WHERE state = 'WAITING'` that makes a move race-safe is SQL in P06 / P07 (DEC-013);
this table is what that statement's `WHERE` and `SET` must agree with.

- WAITING: a candidate, no budget held.
- ADMITTED: admitted by a cycle, budget held, no look sent yet.
- ACTIVE: its looks are being planned / flown, budget held.
- DONE: an ACTIVE task reached its end (LOS). EXPIRED: its end came before it ever ran (from
  WAITING: it was never admitted; from ADMITTED: admitted but no look was flown).
- DROPPED: removed on purpose (operator, object gone, replaced), from any non-terminal state.
DONE, EXPIRED and DROPPED are terminal and free the budget (the task is `released`).
"""

from __future__ import annotations

from enum import Enum

from srs.domain.errors import DomainError


class TaskState(Enum):
    WAITING = "WAITING"
    ADMITTED = "ADMITTED"
    ACTIVE = "ACTIVE"
    DONE = "DONE"
    EXPIRED = "EXPIRED"
    DROPPED = "DROPPED"


LEGAL_MOVES: dict[TaskState, frozenset[TaskState]] = {
    TaskState.WAITING: frozenset({TaskState.ADMITTED, TaskState.EXPIRED, TaskState.DROPPED}),
    TaskState.ADMITTED: frozenset({TaskState.ACTIVE, TaskState.EXPIRED, TaskState.DROPPED}),
    TaskState.ACTIVE: frozenset({TaskState.DONE, TaskState.DROPPED}),
    TaskState.DONE: frozenset(),
    TaskState.EXPIRED: frozenset(),
    TaskState.DROPPED: frozenset(),
}
BUDGET_HOLDING = frozenset({TaskState.ADMITTED, TaskState.ACTIVE})


class TaskTransitionError(DomainError):
    """A task was asked to make a move the lifecycle does not allow (the API maps it to 409)."""

    def __init__(self, current: TaskState, target: TaskState) -> None:
        super().__init__(f"illegal task transition {current.value} -> {target.value}")
        self.current = current
        self.target = target


def is_terminal(state: TaskState) -> bool:
    return not LEGAL_MOVES[state]


def transition(current: TaskState, target: TaskState) -> TaskState:
    """`target` if the move is legal, else `TaskTransitionError`; a repeat is not a move."""
    if target not in LEGAL_MOVES[current]:
        raise TaskTransitionError(current, target)
    return target


def state_at_end(current: TaskState) -> TaskState:
    """The state of a task whose end time has passed (`end_us <= now`, the cycle's release rule).

    A terminal task stays as it is; every other state has exactly one outcome.
    """
    if is_terminal(current):
        return current
    return TaskState.DONE if current is TaskState.ACTIVE else TaskState.EXPIRED
