"""PHY-23: cue box half-angle atan(k sigma / R). Golden source: GT_PHYSICS.md (PHY-23).

sigma_along 1970 m, k 3, range 1000000 m gives 0.338614 deg; tolerance 1e-6 deg. Property: the
half-angle is monotonic non-decreasing in TLE age (hypothesis, over the configured model).
"""

from __future__ import annotations

import pytest
from hypothesis import given
from hypothesis import strategies as st

from srs.domain.errors import InvariantError
from srs.domain.orbit.cue import (
    CueModel,
    cue_half_angle_deg,
    cue_half_angle_for_age_deg,
    sigma_along_m,
    tle_age_us,
)
from srs.domain.time.units import US_PER_DAY

pytestmark = pytest.mark.gate("PHY-23")

SIGMA_ALONG_M = 1970
K = 3
RANGE_M = 1_000_000
EXPECTED_DEG = 0.338614
TOLERANCE_DEG = 1e-6
AGE_LIMIT_US = 60 * US_PER_DAY  # two months of TLE age


def test_phy_23_cue_half_angle() -> None:
    assert cue_half_angle_deg(K, SIGMA_ALONG_M, RANGE_M) == pytest.approx(
        EXPECTED_DEG, abs=TOLERANCE_DEG
    )


@given(
    k=st.floats(min_value=0.5, max_value=10.0),
    sigma_epoch_m=st.floats(min_value=0.0, max_value=5_000.0),
    growth=st.floats(min_value=0.0, max_value=5_000.0),
    range_m=st.floats(min_value=1_000.0, max_value=5_000_000.0),
    younger_us=st.integers(min_value=0, max_value=AGE_LIMIT_US),
    extra_us=st.integers(min_value=0, max_value=AGE_LIMIT_US),
)
def test_phy_23_property_half_angle_is_monotonic_in_tle_age(
    k: float, sigma_epoch_m: float, growth: float, range_m: float, younger_us: int, extra_us: int
) -> None:
    model = CueModel(k, sigma_epoch_m, growth)
    younger = cue_half_angle_for_age_deg(model, younger_us, range_m)
    older = cue_half_angle_for_age_deg(model, younger_us + extra_us, range_m)
    assert older >= younger


def test_phy_23_the_box_grows_with_age_and_shrinks_with_range() -> None:
    model = CueModel(K, 1000.0, 1000.0)
    assert sigma_along_m(model, 2 * US_PER_DAY) == pytest.approx(3000.0)
    assert cue_half_angle_for_age_deg(model, 3 * US_PER_DAY, RANGE_M) > cue_half_angle_for_age_deg(
        model, 0, RANGE_M
    )
    assert cue_half_angle_deg(K, SIGMA_ALONG_M, 2 * RANGE_M) < cue_half_angle_deg(
        K, SIGMA_ALONG_M, RANGE_M
    )


def test_phy_23_age_is_never_negative() -> None:
    assert tle_age_us(now_us=100, epoch_us=250) == 0
    assert tle_age_us(now_us=250, epoch_us=100) == 150
    model = CueModel(K, 1000.0, 1000.0)
    assert sigma_along_m(model, -5) == sigma_along_m(model, 0)


@pytest.mark.parametrize(
    "bad", [(0, 1.0, 1.0), (3, -1.0, 1.0), (3, 1.0, -1.0)], ids=["k", "epoch", "growth"]
)
def test_phy_23_an_invalid_model_is_refused(bad: tuple[float, float, float]) -> None:
    with pytest.raises(InvariantError):
        CueModel(*bad)


def test_phy_23_invalid_geometry_is_refused() -> None:
    with pytest.raises(InvariantError):
        cue_half_angle_deg(K, SIGMA_ALONG_M, 0.0)
    with pytest.raises(InvariantError):
        cue_half_angle_deg(K, -1.0, RANGE_M)
