"""Tier 1 capacity budgets: receive beams and transmit occupancy, admitted in rank order.

Rules from the proposed architecture section 2 (capacity budgets;
Sutra's per-beam `SET NX` locks in `beam_allocator.py` are a lesson, not a port: beams here are a
budget counted from rows, never a per-pass hold, FND/DEC-013).

`occupancy(task) = dwell_us / revisit_us` is **timeline occupancy** (serial looks, no pulse
interleaving; not RF duty). The switch guard is not charged here: it would contradict the T1-03 /
T1-04 sums and is covered by the headroom 1 - 0.70 - 0.20 = 0.10 and charged in Tier 2 (N8).
ASSUMPTION (N8): a task holds its budget from admission to LOS and all admitted tasks are summed
without time resolution: conservative, per section 2; a time-resolved sum is P07 tuning.

Occupancy is summed **exactly** with `fractions.Fraction` and the cap is a `Fraction`: floats drift
(7 x 0.1 = 0.7000000000000001 > 0.70 would refuse a task that fits, N1). A float cap is refused;
`cap_from_decimal` builds it from the decimal text (`Fraction(str(x))`, never `Fraction(0.70)`).

ASSUMPTION (N2, admission rule): `admit_in_order` walks the tasks in `(-score, task_id)` order; a
task that fails a budget WAITS with its reason and the walk **continues**, so a smaller task
further down may still fit. The price is starvation: a large high-score task that never fits
keeps waiting while small ones are admitted around it. Stopping at the first failure would let
one large task block every other, which is worse for a radar timeline.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from fractions import Fraction

from srs.domain.errors import InvariantError
from srs.domain.tier1.errors import ConfigInvalid
from srs.domain.tier1.task import Tier1Task, WaitReason, rank_key


def cap_from_decimal(value: float | str) -> Fraction:
    """The cap as an exact fraction of its decimal text: 0.70 -> 7/10 (N1)."""
    return Fraction(str(value))


@dataclass(frozen=True, slots=True)
class Budget:
    """`rx_beams_total` beam-weight slots, `rx_beams_per_object` used by each task, tx cap."""

    rx_beams_total: int
    rx_beams_per_object: int
    tx_occupancy_cap: Fraction

    def __post_init__(self) -> None:
        if not isinstance(self.tx_occupancy_cap, Fraction):
            raise ConfigInvalid("tx_occupancy_cap", "must be a Fraction (use cap_from_decimal)")
        if self.rx_beams_per_object < 1 or self.rx_beams_total < self.rx_beams_per_object:
            raise ConfigInvalid("rx_beams", "need 1 <= rx_beams_per_object <= rx_beams_total")
        if not 0 < self.tx_occupancy_cap <= 1:
            raise ConfigInvalid("tx_occupancy_cap", "must be in (0, 1]")


@dataclass(frozen=True, slots=True)
class Usage:
    """What the admitted and active tasks hold: a count (beams follow) and exact occupancy."""

    tasks: int
    occupancy: Fraction

    def rx_beams(self, budget: Budget) -> int:
        return self.tasks * budget.rx_beams_per_object


EMPTY_USAGE = Usage(0, Fraction(0))


def occupancy(task: Tier1Task) -> Fraction:
    """Exact timeline occupancy of one task: dwell_us / revisit_us."""
    return Fraction(task.dwell_us, task.revisit_us)


def usage_of(tasks: Iterable[Tier1Task]) -> Usage:
    """The usage of tasks that are already ADMITTED / ACTIVE (an input of the cycle)."""
    count, total = 0, Fraction(0)
    for task in tasks:
        count += 1
        total += occupancy(task)
    return Usage(count, total)


def try_admit(budget: Budget, usage: Usage, task: Tier1Task) -> Usage | WaitReason:
    """The usage after admitting `task`, or the reason it does not fit (beams first, then tx)."""
    if (usage.tasks + 1) * budget.rx_beams_per_object > budget.rx_beams_total:
        return WaitReason.BEAM_LIMIT
    after = usage.occupancy + occupancy(task)
    if after > budget.tx_occupancy_cap:
        return WaitReason.TX_BUDGET
    return Usage(usage.tasks + 1, after)


@dataclass(frozen=True, slots=True)
class Refused:
    task: Tier1Task
    reason: WaitReason


@dataclass(frozen=True, slots=True)
class Admission:
    """Result of one walk: admitted and refused tasks, both in rank order, and the new usage."""

    admitted: tuple[Tier1Task, ...]
    refused: tuple[Refused, ...]
    usage: Usage


def admit_in_order(
    budget: Budget, tasks: Iterable[Tier1Task], held: Usage = EMPTY_USAGE
) -> Admission:
    """Admit in `(-score, task_id)` order against both budgets, continuing after a refusal (N2).

    `held` is the usage of tasks admitted or active before this call. The input order does not
    matter: the walk sorts first, so the same set gives the same result (T1-06).
    """
    ranked = sorted(tasks, key=rank_key)
    ids = [task.task_id for task in ranked]
    if len(set(ids)) != len(ids):
        raise InvariantError("task_id", "task ids must be unique within a cycle")
    admitted: list[Tier1Task] = []
    refused: list[Refused] = []
    usage = held
    for task in ranked:
        outcome = try_admit(budget, usage, task)
        if isinstance(outcome, WaitReason):
            refused.append(Refused(task, outcome))
        else:
            usage = outcome
            admitted.append(task)
    return Admission(tuple(admitted), tuple(refused), usage)
