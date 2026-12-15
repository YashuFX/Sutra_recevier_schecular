"""Tier 1 configuration: weights, priority values, horizon, admission lead and the budgets.

Ported in shape from the Sutra scheduler (SUTRA = suTra_simulation, HEAD eec7469, READ-ONLY)
`backend/fast-scheduler-service/src/api/features/scheduling/scheduler_config.py` (RULES R1.6):
the priority values LOW 0.0 / NORMAL 0.5 / HIGH 1.0, the default mission importance 0.5 and the
600 s horizon are Sutra's. **The weight mapping is not** (FND-010): Sutra has revisit 0.15 and
"mode" 0.10, the proposed architecture section 2 and GT T1-01 have w_m 0.15 and w_r 0.10. The
weights are therefore named `w_p, w_t, w_m, w_r` here and are never read through Sutra's keys.

The domain holds no default of its own (RULES R3.5): every value arrives from
`Settings.tier1_config()` (P03 S2), which names the source of each default. Validation happens
when the object is built (T1-02), so nothing downstream re-checks a weight.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from enum import Enum

from srs.domain.tier1.capacity import Budget
from srs.domain.tier1.errors import ConfigInvalid

WEIGHT_SUM_TOL = 1e-9  # GT T1-02 / phase file: weights sum to 1 to 1e-9


class Priority(Enum):
    """Operator priority of a task (Sutra `DEFAULT_PRIORITY_VALUES` keys)."""

    LOW = "LOW"
    NORMAL = "NORMAL"
    HIGH = "HIGH"


def _unit_interval(field: str, value: float) -> None:
    if not math.isfinite(value) or not 0.0 <= value <= 1.0:
        raise ConfigInvalid(field, f"must be a number in [0, 1], got {value!r}")


@dataclass(frozen=True, slots=True)
class Weights:
    """S = w_p*P + w_t*deadline + w_m*mission + w_r*revisit (proposed architecture section 2)."""

    w_p: float
    w_t: float
    w_m: float
    w_r: float

    def __post_init__(self) -> None:
        values = (self.w_p, self.w_t, self.w_m, self.w_r)
        for name, value in zip(("w_p", "w_t", "w_m", "w_r"), values, strict=True):
            if not math.isfinite(value) or value < 0.0:
                raise ConfigInvalid(name, f"must be a finite number >= 0, got {value!r}")
        if abs(math.fsum(values) - 1.0) > WEIGHT_SUM_TOL:
            raise ConfigInvalid("weights", f"must sum to 1 (+-{WEIGHT_SUM_TOL}), got {values!r}")


@dataclass(frozen=True, slots=True)
class PriorityValues:
    """Numeric value of each priority, each in [0, 1] (Sutra `DEFAULT_PRIORITY_VALUES`)."""

    low: float
    normal: float
    high: float

    def __post_init__(self) -> None:
        for name, value in (("low", self.low), ("normal", self.normal), ("high", self.high)):
            _unit_interval(f"priority_values.{name}", value)

    def value_of(self, priority: Priority) -> float:
        return {
            Priority.LOW: self.low,
            Priority.NORMAL: self.normal,
            Priority.HIGH: self.high,
        }[priority]


@dataclass(frozen=True, slots=True)
class Tier1Config:
    """Everything `score` and `capacity` read; frozen and validated at construction.

    `default_mission_importance` None means the neutral fallback applies (Sutra `mission.py`).
    `max_pass_s` pads the caller's pass-search window (phase file, "How Tier 1 consumes P02");
    `plan_cycle` itself never reads it.
    """

    weights: Weights
    priority_values: PriorityValues
    default_mission_importance: float | None
    horizon_s: int
    admit_lead_s: int
    max_pass_s: int
    budget: Budget

    def __post_init__(self) -> None:
        if self.default_mission_importance is not None:
            _unit_interval("default_mission_importance", self.default_mission_importance)
        for name, value in (("horizon_s", self.horizon_s), ("max_pass_s", self.max_pass_s)):
            if value <= 0:
                raise ConfigInvalid(name, f"must be > 0, got {value}")
        if self.admit_lead_s < 0 or self.admit_lead_s > self.horizon_s:
            raise ConfigInvalid("admit_lead_s", "must be in 0..horizon_s")
