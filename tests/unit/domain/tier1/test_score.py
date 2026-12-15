"""Score factors, the mission chain and the explanation (P03 T1; rules of Sutra scoring.py)."""

from __future__ import annotations

import math

import pytest
from tests.golden.tier1_fixture import GT_CONFIG, NOW_US

from srs.domain.errors import InvariantError
from srs.domain.tier1.config import Priority
from srs.domain.tier1.score import (
    NEUTRAL_MISSION_IMPORTANCE,
    MissionSource,
    RevisitBasis,
    ScoreFactors,
    ScoreInputs,
    deadline_urgency,
    explain_score,
    resolve_mission_importance,
    revisit_urgency,
    score_task,
)
from srs.domain.time.units import US_PER_SECOND

HORIZON_S = 600


def test_deadline_urgency_is_zero_at_a_full_horizon_and_one_when_due() -> None:
    assert deadline_urgency(NOW_US + HORIZON_S * US_PER_SECOND, NOW_US, HORIZON_S) == 0.0
    assert deadline_urgency(NOW_US + 300 * US_PER_SECOND, NOW_US, HORIZON_S) == 0.5
    assert deadline_urgency(NOW_US, NOW_US, HORIZON_S) == 1.0


def test_deadline_urgency_is_clamped_both_ways() -> None:
    assert deadline_urgency(NOW_US - 5 * US_PER_SECOND, NOW_US, HORIZON_S) == 1.0  # overdue
    assert deadline_urgency(NOW_US + 9_000 * US_PER_SECOND, NOW_US, HORIZON_S) == 0.0


def test_deadline_urgency_without_a_horizon_is_zero() -> None:
    assert deadline_urgency(NOW_US, NOW_US, 0) == 0.0


def test_revisit_urgency_cases() -> None:
    assert revisit_urgency(NOW_US, None, None) == (0.0, RevisitBasis.NO_INTERVAL)
    assert revisit_urgency(NOW_US, NOW_US - 1, 0) == (0.0, RevisitBasis.NO_INTERVAL)
    assert revisit_urgency(NOW_US, None, 1_000_000) == (0.0, RevisitBasis.NEVER_SEEN)
    assert revisit_urgency(NOW_US, NOW_US - 250_000, 1_000_000) == (0.25, RevisitBasis.ELAPSED)
    assert revisit_urgency(NOW_US, NOW_US - 9_000_000, 1_000_000) == (1.0, RevisitBasis.ELAPSED)
    assert revisit_urgency(NOW_US, NOW_US + 5, 1_000_000) == (0.0, RevisitBasis.ELAPSED)


def test_mission_chain_task_then_config_then_neutral() -> None:
    assert resolve_mission_importance(0.9, 0.2) == (0.9, MissionSource.TASK)
    assert resolve_mission_importance(None, 0.2) == (0.2, MissionSource.CONFIG_DEFAULT)
    assert resolve_mission_importance(None, None) == (
        NEUTRAL_MISSION_IMPORTANCE,
        MissionSource.NEUTRAL_FALLBACK,
    )


def test_mission_importance_is_clamped_and_nan_is_refused() -> None:
    assert resolve_mission_importance(7.0, None) == (1.0, MissionSource.TASK)
    assert resolve_mission_importance(-1.0, None) == (0.0, MissionSource.TASK)
    with pytest.raises(InvariantError):
        resolve_mission_importance(math.nan, 0.5)


@pytest.mark.parametrize("bad", [-0.1, 1.1, math.nan])
def test_a_factor_outside_the_unit_interval_is_refused(bad: float) -> None:
    with pytest.raises(InvariantError):
        ScoreFactors(bad, 0.0, 0.0, 0.0)


def test_explain_gives_the_four_terms_the_weights_and_the_sources() -> None:
    inputs = ScoreInputs(
        Priority.HIGH, NOW_US + 300 * US_PER_SECOND, None, 1_000_000, NOW_US - 500_000
    )
    result = explain_score(inputs, NOW_US, GT_CONFIG)
    assert result.factors.priority == 1.0
    assert result.factors.deadline_urgency == 0.5
    assert result.factors.mission_importance == 0.5
    assert result.factors.revisit_urgency == 0.5
    assert result.weights == GT_CONFIG.weights
    assert result.mission_source is MissionSource.CONFIG_DEFAULT
    assert result.revisit_basis is RevisitBasis.ELAPSED
    assert result.score == pytest.approx(0.40 + 0.175 + 0.075 + 0.05, abs=1e-12)
    assert score_task(inputs, NOW_US, GT_CONFIG) == result.score


def test_a_fresh_pass_task_has_zero_revisit_urgency_and_says_why() -> None:
    """N3: last_seen is None for a new pass, so the term is 0 and the basis names it."""
    inputs = ScoreInputs(Priority.NORMAL, NOW_US, revisit_us=1_000_000)
    result = explain_score(inputs, NOW_US, GT_CONFIG)
    assert result.factors.revisit_urgency == 0.0
    assert result.revisit_basis is RevisitBasis.NEVER_SEEN


def test_the_score_is_not_rounded_to_six_decimals() -> None:
    inputs = ScoreInputs(Priority.NORMAL, NOW_US + 123_457)
    value = score_task(inputs, NOW_US, GT_CONFIG)
    assert value != round(value, 6)
