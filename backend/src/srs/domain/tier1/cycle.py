"""`plan_cycle`: one pure, deterministic Tier 1 decision (P03 T3).

Ported in intent from the Sutra scheduler (READ-ONLY, HEAD eec7469)
`backend/fast-scheduler-service/src/api/features/scheduling/scheduling_cycle.py`
(`collect_candidates`, `rank`, `unschedulable`; RULES R1.6): candidates bounded by the horizon and
a reason for everything that is not admitted. Changed: ordering is `(-score, task_id)`, there is no
preemption, no beam lock and no experiment join (P07), and no row, clock or Settings: the function
receives values and `now_us`.

Steps, in order:
1. a held task (ADMITTED / ACTIVE) with `end_us <= now_us` is released and its budget is freed;
2. a candidate with `end_us <= now_us` is expired (it ended before it was admitted);
3. a candidate needed later than `now + horizon_s` is not a candidate yet (inclusive: exactly
   `horizon_s` is in, one microsecond more is out, N4);
4. a candidate needed later than `now + admit_lead_s` waits `NOT_DUE` (inclusive, N4); a task
   already in view (`need_us <= now_us`) is due;
5. the due candidates are admitted in `(-score, task_id)` order against both budgets on top of
   the tasks still held (`admit_in_order`, N2).
"""

from __future__ import annotations

from dataclasses import dataclass

from srs.domain.errors import InvariantError
from srs.domain.tier1.capacity import admit_in_order, usage_of
from srs.domain.tier1.config import Tier1Config
from srs.domain.tier1.result import Tier1Result, Waiting
from srs.domain.tier1.task import Tier1Task, WaitReason, rank_key
from srs.domain.time.units import US_PER_SECOND


@dataclass(frozen=True, slots=True)
class CycleInput:
    """Everything one cycle reads: the configuration, the candidates and the held tasks.

    `held` are the tasks already ADMITTED or ACTIVE (counted from rows by the caller, P07); they
    keep their budget until their end. Task ids are unique over both groups.
    """

    config: Tier1Config
    candidates: tuple[Tier1Task, ...]
    held: tuple[Tier1Task, ...] = ()


def _check_unique_ids(inputs: CycleInput) -> None:
    ids = [task.task_id for task in (*inputs.held, *inputs.candidates)]
    if len(set(ids)) != len(ids):
        raise InvariantError("task_id", "task ids must be unique over candidates and held tasks")


def _end_order(task: Tier1Task) -> tuple[int, int]:
    return (task.end_us, task.task_id)


def plan_cycle(inputs: CycleInput, now_us: int) -> Tier1Result:
    """Rank, release, admit and explain: the same inputs give the same result and bytes."""
    _check_unique_ids(inputs)
    config = inputs.config
    horizon_us = config.horizon_s * US_PER_SECOND
    lead_us = config.admit_lead_s * US_PER_SECOND
    released = sorted((t for t in inputs.held if t.end_us <= now_us), key=_end_order)
    still_held = [t for t in inputs.held if t.end_us > now_us]
    expired = sorted((t for t in inputs.candidates if t.end_us <= now_us), key=_end_order)
    live = [t for t in inputs.candidates if t.end_us > now_us]
    beyond = sorted(t.task_id for t in live if t.need_us - now_us > horizon_us)
    in_horizon = [t for t in live if t.need_us - now_us <= horizon_us]
    not_due = [t for t in in_horizon if t.need_us - now_us > lead_us]
    due = [t for t in in_horizon if t.need_us - now_us <= lead_us]
    admission = admit_in_order(config.budget, due, usage_of(still_held))
    waiting = [Waiting(t, WaitReason.NOT_DUE) for t in not_due]
    waiting += [Waiting(r.task, r.reason) for r in admission.refused]
    waiting.sort(key=lambda w: rank_key(w.task))
    return Tier1Result(
        now_us=now_us,
        admitted=admission.admitted,
        waiting=tuple(waiting),
        released=tuple(released),
        expired=tuple(expired),
        beyond_horizon=tuple(beyond),
        usage_after=admission.usage,
    )
