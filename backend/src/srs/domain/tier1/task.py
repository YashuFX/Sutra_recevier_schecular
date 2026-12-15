"""The Tier 1 task value, the wait reasons and the ranking key.

`Tier1Task` is what the planner ranks and admits: a value, never a row (A1). The score is an
input (N3): `score.py` computes it from the factors, `plan_cycle` consumes it, so GT T1-03 /
T1-05 can give scores directly. Ranking is `(-score, task_id)`: ties break by id ascending, and
the result does not depend on the order the tasks arrive in (R3.9; Sutra orders by end time).
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from enum import Enum

from srs.domain.errors import InvariantError


class WaitReason(Enum):
    """Why a task is not admitted this cycle: no task waits without one (Sutra `unschedulable`)."""

    BEAM_LIMIT = "BEAM_LIMIT"
    TX_BUDGET = "TX_BUDGET"
    NOT_DUE = "NOT_DUE"  # in the horizon but its need is further away than the admit lead (T1-05)


@dataclass(frozen=True, slots=True)
class Tier1Task:
    """A candidate look series: ranked by `score`, charged `dwell_us / revisit_us` of transmit.

    `need_us` is when the task must start (a pass: AOS), `end_us` when it ends (LOS) and frees its
    budget. `revisit_us` is the occupancy denominator; the revisit *urgency* input is a different
    value (`last_seen_us`, `score.py`).
    """

    task_id: int
    score: float
    need_us: int
    end_us: int
    dwell_us: int
    revisit_us: int

    def __post_init__(self) -> None:
        if not math.isfinite(self.score):
            raise InvariantError("score", "must be a finite number")
        if self.dwell_us <= 0 or self.revisit_us <= 0:
            raise InvariantError("dwell_us", "dwell_us and revisit_us must be > 0")
        if self.dwell_us > self.revisit_us:
            # P03 PHASE-CHECK P03-PHY-F02 / P04 D9: occupancy > 1 cannot be executed; refusing it
            # here keeps it from hiding as a TX_BUDGET wait in every cycle.
            raise InvariantError("dwell_us", "must not exceed revisit_us (occupancy > 1)")
        if self.end_us < self.need_us:
            raise InvariantError("end_us", "a task cannot end before it is needed")


def rank_key(task: Tier1Task) -> tuple[float, int]:
    """Highest score first; equal scores by task_id ascending."""
    return (-task.score, task.task_id)
