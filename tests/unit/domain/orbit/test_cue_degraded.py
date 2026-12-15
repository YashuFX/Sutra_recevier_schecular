"""Cue box age-squared term and the per-look DEGRADED flag (P04 D3, N-C5, Physics P-N6)."""

from __future__ import annotations

import pytest
from hypothesis import given
from hypothesis import strategies as st

from srs.domain.errors import InvariantError
from srs.domain.orbit.beam import BeamConfig, coverage_radius_deg
from srs.domain.orbit.cue import (
    CueModel,
    DegradedReason,
    cue_half_angle_for_age_deg,
    evaluate_cue,
    sigma_along_m,
)
from srs.domain.time.units import US_PER_DAY

KM = 1000.0
EPOCH_US = 1_800_000_000_000_000
LINEAR = CueModel(3.0, 1000.0, 1000.0)  # the P02 defaults: no age-squared term, no stale rule
RADIUS_3_DEG = coverage_radius_deg(BeamConfig(3.0, 3.0))  # TX-limited default: 1.5 deg


def test_the_age_squared_term_defaults_to_zero_and_leaves_the_linear_model_alone() -> None:
    assert LINEAR.sigma_accel_m_per_day2 == 0.0
    assert LINEAR.stale_age_us is None
    assert sigma_along_m(LINEAR, 2 * US_PER_DAY) == pytest.approx(3000.0)
    quadratic = CueModel(3.0, 1000.0, 1000.0, 100.0)
    assert sigma_along_m(quadratic, 2 * US_PER_DAY) == pytest.approx(3000.0 + 100.0 * 4)
    assert sigma_along_m(quadratic, 0) == 1000.0


@given(
    sigma2=st.floats(min_value=0.0, max_value=2_000.0),
    younger_us=st.integers(min_value=0, max_value=60 * US_PER_DAY),
    extra_us=st.integers(min_value=0, max_value=60 * US_PER_DAY),
    range_m=st.floats(min_value=1_000.0, max_value=5_000_000.0),
)
def test_the_box_stays_monotonic_in_age_with_the_age_squared_term(
    sigma2: float, younger_us: int, extra_us: int, range_m: float
) -> None:
    model = CueModel(3.0, 1000.0, 1000.0, sigma2)
    assert cue_half_angle_for_age_deg(model, younger_us + extra_us, range_m) >= (
        cue_half_angle_for_age_deg(model, younger_us, range_m)
    )


@pytest.mark.parametrize(
    ("kwargs", "field"),
    [
        ({"sigma_accel_m_per_day2": -1.0}, "sigma_accel_m_per_day2"),
        ({"stale_age_us": 0}, "stale_age_us"),
        ({"stale_age_us": -5}, "stale_age_us"),
    ],
)
def test_a_bad_age_squared_or_stale_value_is_refused(kwargs: dict[str, float], field: str) -> None:
    with pytest.raises(InvariantError) as error:
        CueModel(3.0, 1000.0, 1000.0, **kwargs)  # type: ignore[arg-type] # test passes a dict
    assert error.value.field == field


def test_the_same_cue_is_fine_at_the_1500_km_entry_and_degraded_at_the_450_km_top() -> None:
    """N-C5: 4 days old, sigma 5 km, 3-sigma box 15 km: 15 / 1500 = 0.57 deg, 15 / 450 = 1.91."""
    t_look_us = EPOCH_US + 4 * US_PER_DAY
    entry = evaluate_cue(LINEAR, EPOCH_US, t_look_us, 1500 * KM, RADIUS_3_DEG)
    culmination = evaluate_cue(LINEAR, EPOCH_US, t_look_us, 450 * KM, RADIUS_3_DEG)
    assert entry.half_angle_deg == pytest.approx(0.5729, abs=1e-3)
    assert culmination.half_angle_deg == pytest.approx(1.9091, abs=1e-3)
    assert not entry.degraded
    assert entry.explanation == ""
    assert culmination.degraded
    assert culmination.reasons == (DegradedReason.BOX_TOO_WIDE,)
    assert culmination.explanation == "BOX_TOO_WIDE"
    assert culmination.sigma_m == entry.sigma_m == pytest.approx(5000.0)


def test_the_age_is_the_look_time_minus_the_epoch_and_never_negative() -> None:
    young = evaluate_cue(LINEAR, EPOCH_US, EPOCH_US + US_PER_DAY, 450 * KM, RADIUS_3_DEG)
    old = evaluate_cue(LINEAR, EPOCH_US, EPOCH_US + 4 * US_PER_DAY, 450 * KM, RADIUS_3_DEG)
    assert (young.age_us, old.age_us) == (US_PER_DAY, 4 * US_PER_DAY)
    assert not young.degraded
    assert old.degraded  # the same cue at the same range, later: per look, not per cue
    skewed = evaluate_cue(LINEAR, EPOCH_US, EPOCH_US - 5, 450 * KM, RADIUS_3_DEG)
    assert skewed.age_us == 0


def test_a_cue_older_than_the_backstop_is_degraded_even_when_the_box_fits() -> None:
    model = CueModel(3.0, 1000.0, 1000.0, 0.0, 3 * US_PER_DAY)
    at_limit = evaluate_cue(model, EPOCH_US, EPOCH_US + 3 * US_PER_DAY, 1500 * KM, RADIUS_3_DEG)
    over = evaluate_cue(model, EPOCH_US, EPOCH_US + 3 * US_PER_DAY + 1, 1500 * KM, RADIUS_3_DEG)
    assert not at_limit.degraded  # the box at 3 days and 1500 km is 0.4 deg; the limit is exclusive
    assert over.reasons == (DegradedReason.STALE_TLE,)


def test_a_cue_can_be_degraded_for_both_reasons() -> None:
    model = CueModel(3.0, 1000.0, 1000.0, 0.0, 3 * US_PER_DAY)
    both = evaluate_cue(model, EPOCH_US, EPOCH_US + 10 * US_PER_DAY, 450 * KM, RADIUS_3_DEG)
    assert both.reasons == (DegradedReason.BOX_TOO_WIDE, DegradedReason.STALE_TLE)
    assert both.explanation == "BOX_TOO_WIDE, STALE_TLE"


@pytest.mark.parametrize(
    ("beamwidth_deg", "fine_age_days", "degraded_age_days"),
    [(1.0, 0.1, 2), (3.0, 2, 4), (5.0, 4, 7)],
)
def test_the_geometric_rule_follows_the_configured_beamwidth(
    beamwidth_deg: float, fine_age_days: float, degraded_age_days: float
) -> None:
    """P-N6: 3 days is too loose at 1 deg, so the flag is geometric; each beamwidth has its age."""
    radius = coverage_radius_deg(BeamConfig(beamwidth_deg, beamwidth_deg))
    fine = EPOCH_US + int(fine_age_days * US_PER_DAY)
    bad = EPOCH_US + int(degraded_age_days * US_PER_DAY)
    assert not evaluate_cue(LINEAR, EPOCH_US, fine, 450 * KM, radius).degraded
    assert evaluate_cue(LINEAR, EPOCH_US, bad, 450 * KM, radius).degraded
