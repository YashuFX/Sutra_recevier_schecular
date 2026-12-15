"""Tier1Config validation (P03 T1; GT T1-02 covers the weights, this the rest)."""

from __future__ import annotations

import math
from dataclasses import replace
from fractions import Fraction

import pytest
from tests.golden.tier1_fixture import GT_CONFIG

from srs.domain.tier1.capacity import Budget, cap_from_decimal
from srs.domain.tier1.config import Priority, PriorityValues, Weights
from srs.domain.tier1.errors import ConfigInvalid


def test_weights_must_be_finite() -> None:
    with pytest.raises(ConfigInvalid):
        Weights(math.nan, 0.5, 0.25, 0.25)
    with pytest.raises(ConfigInvalid):
        Weights(math.inf, 0.0, 0.0, 0.0)


def test_weights_summing_to_one_within_1e_9_are_accepted() -> None:
    Weights(0.40, 0.35, 0.15, 0.10 + 5e-10)
    with pytest.raises(ConfigInvalid):
        Weights(0.40, 0.35, 0.15, 0.10 + 5e-9)


def test_priority_values_are_looked_up_by_priority() -> None:
    values = GT_CONFIG.priority_values
    assert [values.value_of(p) for p in Priority] == [0.0, 0.5, 1.0]


@pytest.mark.parametrize("bad", [-0.1, 1.5, math.nan])
def test_priority_values_outside_the_unit_interval_are_refused(bad: float) -> None:
    with pytest.raises(ConfigInvalid):
        PriorityValues(low=bad, normal=0.5, high=1.0)


def test_config_refuses_bad_scalars() -> None:
    for change in (
        {"default_mission_importance": 1.5},
        {"horizon_s": 0},
        {"max_pass_s": 0},
        {"admit_lead_s": -1},
        {"admit_lead_s": 601},
    ):
        with pytest.raises(ConfigInvalid):
            replace(GT_CONFIG, **change)
    assert replace(GT_CONFIG, default_mission_importance=None).default_mission_importance is None


def test_budget_refuses_a_float_cap_and_bad_counts() -> None:
    with pytest.raises(ConfigInvalid):
        Budget(140, 7, 0.70)  # type: ignore[arg-type]  # the float cap is what the test refuses
    for args in ((140, 0, Fraction(7, 10)), (6, 7, Fraction(7, 10))):
        with pytest.raises(ConfigInvalid):
            Budget(*args)
    for cap in (Fraction(0), Fraction(11, 10)):
        with pytest.raises(ConfigInvalid):
            Budget(140, 7, cap)


def test_cap_from_decimal_is_the_exact_decimal_not_the_binary_float() -> None:
    """N1: Fraction(0.70) is 0.6999999999999999555...; the cap must be exactly 7/10."""
    assert cap_from_decimal(0.70) == Fraction(7, 10)
    assert cap_from_decimal("0.70") == Fraction(7, 10)
    assert Fraction(0.70) != Fraction(7, 10)
