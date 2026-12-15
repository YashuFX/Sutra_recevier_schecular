"""Task score: S = w_p*priority + w_t*deadline + w_m*mission + w_r*revisit, each factor in [0, 1].

Ported (rules, as pure functions of int64 us and plain values) from the Sutra scheduler (READ-ONLY,
HEAD eec7469) `backend/fast-scheduler-service/src/api/features/scheduling/scoring.py` and
`mission.py` (RULES R1.6): the clamp, the deadline urgency `1 - slack / horizon`, the revisit
urgency `elapsed / interval`, the per-term `explain`, and the mission chain task value -> configured
default -> neutral 0.5 with its source tag. Changed: no datetime, no ORM row, no logger, a NaN is
refused instead of falling back, and the **score is not rounded** (Sutra rounds to 6 decimals,
which manufactures ties; GT T1-01 is exact to 1e-12). The weights are `Tier1Config.weights`, never
Sutra's dict (FND-010).

For a pass the slack of Sutra's `(end - now) - duration` is `need_us - now_us` (need = AOS,
end - duration = need): a task that is due now or overdue has deadline urgency 1.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from enum import Enum

from srs.domain.errors import InvariantError
from srs.domain.tier1.config import Priority, Tier1Config, Weights
from srs.domain.time.units import US_PER_SECOND

NEUTRAL_MISSION_IMPORTANCE = 0.5  # Sutra mission.py: the value the retired mode weight returned


class MissionSource(Enum):
    """Which level of the chain supplied the mission importance (Sutra source tags)."""

    TASK = "task"
    CONFIG_DEFAULT = "config_default"
    NEUTRAL_FALLBACK = "neutral_fallback"


class RevisitBasis(Enum):
    """Why the revisit urgency is what it is, so the number can be traced (N3)."""

    NO_INTERVAL = "no_interval"  # the task has no revisit interval: 0, not penalised
    NEVER_SEEN = "never_seen"  # an interval but no last_seen: 0 (a fresh pass has never been live)
    ELAPSED = "elapsed"  # (now - last_seen) / interval, clamped


def clamp01(value: float) -> float:
    return max(0.0, min(1.0, value))


def deadline_urgency(need_us: int, now_us: int, horizon_s: int) -> float:
    """0 with a full horizon of slack, 1 when the task is due (slack <= 0); 0 if no horizon."""
    if horizon_s <= 0:
        return 0.0
    return clamp01(1.0 - (need_us - now_us) / (horizon_s * US_PER_SECOND))


def revisit_urgency(
    now_us: int, last_seen_us: int | None, revisit_us: int | None
) -> tuple[float, RevisitBasis]:
    """Overdue fraction of the revisit interval. `last_seen_us` is not `revisit_us` (N3)."""
    if revisit_us is None or revisit_us <= 0:
        return 0.0, RevisitBasis.NO_INTERVAL
    if last_seen_us is None:
        return 0.0, RevisitBasis.NEVER_SEEN
    return clamp01((now_us - last_seen_us) / revisit_us), RevisitBasis.ELAPSED


def resolve_mission_importance(
    task_value: float | None, config_default: float | None
) -> tuple[float, MissionSource]:
    """Task value, else the configured default, else neutral 0.5; clamped; NaN is refused."""
    if task_value is not None:
        if math.isnan(task_value):
            raise InvariantError("mission_importance", "NaN is not a mission importance")
        return clamp01(task_value), MissionSource.TASK
    if config_default is not None:
        return clamp01(config_default), MissionSource.CONFIG_DEFAULT
    return NEUTRAL_MISSION_IMPORTANCE, MissionSource.NEUTRAL_FALLBACK


@dataclass(frozen=True, slots=True)
class ScoreFactors:
    """The four factors, each checked to be in [0, 1] (NaN fails the comparison)."""

    priority: float
    deadline_urgency: float
    mission_importance: float
    revisit_urgency: float

    def __post_init__(self) -> None:
        for name, value in (
            ("priority", self.priority),
            ("deadline_urgency", self.deadline_urgency),
            ("mission_importance", self.mission_importance),
            ("revisit_urgency", self.revisit_urgency),
        ):
            if not 0.0 <= value <= 1.0:
                raise InvariantError(name, f"must be in [0, 1], got {value!r}")


def weighted_score(factors: ScoreFactors, weights: Weights) -> float:
    """S, unrounded, summed in the fixed order p, t, m, r (the same bytes every run)."""
    return (
        weights.w_p * factors.priority
        + weights.w_t * factors.deadline_urgency
        + weights.w_m * factors.mission_importance
        + weights.w_r * factors.revisit_urgency
    )


@dataclass(frozen=True, slots=True)
class ScoreInputs:
    """What the score of one task depends on, as plain values.

    `revisit_us` (the interval) and `last_seen_us` (when the object was last observed; None for
    a fresh pass task) are different inputs (N3).
    """

    priority: Priority
    need_us: int
    mission_importance: float | None = None
    revisit_us: int | None = None
    last_seen_us: int | None = None


@dataclass(frozen=True, slots=True)
class ScoreExplanation:
    """Per-term breakdown: why a task ranks where it does."""

    factors: ScoreFactors
    weights: Weights
    mission_source: MissionSource
    revisit_basis: RevisitBasis
    score: float


def explain_score(inputs: ScoreInputs, now_us: int, config: Tier1Config) -> ScoreExplanation:
    """The four terms, the weights, the mission source and the score of one task."""
    mission, source = resolve_mission_importance(
        inputs.mission_importance, config.default_mission_importance
    )
    revisit, basis = revisit_urgency(now_us, inputs.last_seen_us, inputs.revisit_us)
    factors = ScoreFactors(
        priority=config.priority_values.value_of(inputs.priority),
        deadline_urgency=deadline_urgency(inputs.need_us, now_us, config.horizon_s),
        mission_importance=mission,
        revisit_urgency=revisit,
    )
    return ScoreExplanation(
        factors, config.weights, source, basis, weighted_score(factors, config.weights)
    )


def score_task(inputs: ScoreInputs, now_us: int, config: Tier1Config) -> float:
    return explain_score(inputs, now_us, config).score
