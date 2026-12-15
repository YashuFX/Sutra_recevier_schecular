"""The Tier 1 configuration header of GT_CORE.md, copied exactly (RULES R5.2): never edit a value.

Source: loop_dev_plan/golden_tests/GT_CORE.md, "Tier 1 (P03)": weights (w_p, w_t, w_m, w_r) =
(0.40, 0.35, 0.15, 0.10); rx_beams_total 140; rx_beams_per_object 7; tx_occupancy_cap 0.70;
admit_lead_s 60; horizon_s 600. The priority values and the default mission importance are the
Sutra `scheduler_config.py` defaults; max_pass_s 1200 is the phase file ASSUMPTION. Test
configuration only: the product reads `Settings.tier1_config()` (P03 S2).
"""

from __future__ import annotations

from srs.domain.tier1.capacity import Budget, cap_from_decimal
from srs.domain.tier1.config import PriorityValues, Tier1Config, Weights
from srs.domain.tier1.task import Tier1Task

NOW_US = 1_793_873_100_000_000  # the C-fixture T0, 2026-11-05T10:05:00Z, used as "now"
GT_WEIGHTS = Weights(w_p=0.40, w_t=0.35, w_m=0.15, w_r=0.10)
GT_BUDGET = Budget(
    rx_beams_total=140, rx_beams_per_object=7, tx_occupancy_cap=cap_from_decimal("0.70")
)
GT_CONFIG = Tier1Config(
    weights=GT_WEIGHTS,
    priority_values=PriorityValues(low=0.0, normal=0.5, high=1.0),
    default_mission_importance=0.5,
    horizon_s=600,
    admit_lead_s=60,
    max_pass_s=1200,
    budget=GT_BUDGET,
)


def task_of(
    task_id: int,
    dwell_us: int,
    revisit_us: int,
    score: float = 0.5,
    need_us: int = NOW_US,
    length_us: int = 60_000_000,
) -> Tier1Task:
    """One candidate; equal scores and a due-now need unless the scenario says otherwise."""
    return Tier1Task(task_id, score, need_us, need_us + length_us, dwell_us, revisit_us)


def t1_06_hashes() -> list[str]:
    """T1-06: the sha256 of the `Tier1Result` of the T1-03 inputs in three shuffled orders.

    The shuffles come from seeded `random.Random` instances, so every process builds the same
    three orders; `PYTHONHASHSEED` must not change the hashes (set iteration, dict order).
    """
    # Local imports keep the module import light for the tests that need only the config.
    import random

    from srs.domain.tier1.cycle import CycleInput, plan_cycle
    from srs.domain.tier1.result import result_sha256

    tasks = [task_of(task_id, 2_000, 100_000) for task_id in range(1, 22)]
    hashes = []
    for seed in (1, 2, 3):
        shuffled = list(tasks)
        random.Random(seed).shuffle(shuffled)  # noqa: S311 -- seeded shuffle, not security
        hashes.append(result_sha256(plan_cycle(CycleInput(GT_CONFIG, tuple(shuffled)), NOW_US)))
    return hashes
