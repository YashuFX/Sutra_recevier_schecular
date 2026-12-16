"""Beamwidth configuration and cue-box coverage at 1, 3 and 5 degrees (P04 D5, DEC-024, N-C4)."""

from __future__ import annotations

import math

import pytest
from hypothesis import given
from hypothesis import strategies as st

from srs.domain.errors import InvariantError
from srs.domain.orbit.beam import (
    ALLOWED_BEAMWIDTHS_DEG,
    CLUSTER_RADIUS_BEAMWIDTHS,
    CLUSTER_SQUINT_BEAMWIDTHS,
    BeamConfig,
    coverage_radius_deg,
    max_covered_sigma_m,
)
from srs.domain.orbit.cue import cue_half_angle_deg
from srs.domain.orbit.errors import BeamConfigInvalid

K = 3.0
RANGES_M = (500_000.0, 1_000_000.0, 2_000_000.0)


@pytest.mark.parametrize("bw", ALLOWED_BEAMWIDTHS_DEG)
@pytest.mark.parametrize("range_m", RANGES_M)
def test_tx_limited_default_radius_is_half_a_beamwidth(bw: float, range_m: float) -> None:
    config = BeamConfig(bw, bw)  # tx_beamwidth defaults to beamwidth
    assert coverage_radius_deg(config) == bw / 2
    expected_m = range_m * math.tan(math.radians(bw / 2)) / K
    assert max_covered_sigma_m(config, range_m, K) == pytest.approx(expected_m, rel=1e-12)


@pytest.mark.parametrize("bw", ALLOWED_BEAMWIDTHS_DEG)
@pytest.mark.parametrize("range_m", RANGES_M)
def test_cluster_limited_radius_is_one_beamwidth_when_tx_is_twice_as_wide(
    bw: float, range_m: float
) -> None:
    config = BeamConfig(bw, 2 * bw)
    assert coverage_radius_deg(config) == bw
    assert BeamConfig(bw, 10 * bw).beamwidth_deg == bw  # a wider TX beam does not grow the cluster
    assert coverage_radius_deg(BeamConfig(bw, 10 * bw)) == bw
    expected_m = range_m * math.tan(math.radians(bw)) / K
    assert max_covered_sigma_m(config, range_m, K) == pytest.approx(expected_m, rel=1e-12)


def test_table_a_figures_at_3_degrees_and_1000_km() -> None:
    """P02 PHASE-CHECK table A: 8.7 km TX-limited, 17.5 km cluster-limited."""
    assert max_covered_sigma_m(BeamConfig(3.0, 3.0), 1_000_000.0, K) == pytest.approx(8_700, abs=50)
    assert max_covered_sigma_m(BeamConfig(3.0, 6.0), 1_000_000.0, K) == pytest.approx(
        17_500, abs=50
    )


def test_the_1_degree_box_is_a_third_and_the_5_degree_box_five_thirds_of_the_3_degree_one() -> None:
    at_3 = max_covered_sigma_m(BeamConfig(3.0, 3.0), 1_000_000.0, K)
    assert max_covered_sigma_m(BeamConfig(1.0, 1.0), 1_000_000.0, K) / at_3 == pytest.approx(
        1 / 3, rel=1e-3
    )
    assert max_covered_sigma_m(BeamConfig(5.0, 5.0), 1_000_000.0, K) / at_3 == pytest.approx(
        5 / 3, rel=1e-3
    )


@given(
    bw=st.sampled_from(ALLOWED_BEAMWIDTHS_DEG),
    factor=st.floats(min_value=0.1, max_value=20.0),
    range_m=st.floats(min_value=1.0e5, max_value=3.0e6),
)
def test_a_box_of_the_maximum_sigma_has_exactly_the_coverage_half_angle(
    bw: float, factor: float, range_m: float
) -> None:
    config = BeamConfig(bw, bw * factor)
    sigma_m = max_covered_sigma_m(config, range_m, K)
    assert cue_half_angle_deg(K, sigma_m, range_m) == pytest.approx(
        coverage_radius_deg(config), rel=1e-9
    )


@pytest.mark.parametrize("bad", [0.0, 2.0, 4.0, 1.5, -3.0, 6.0, float("nan"), float("inf")])
def test_a_beamwidth_outside_1_3_5_is_a_typed_config_error(bad: float) -> None:
    with pytest.raises(BeamConfigInvalid, match="beamwidth_deg"):
        BeamConfig(bad, 3.0)


@pytest.mark.parametrize("bad", [0.0, -1.0, float("nan"), float("inf")])
def test_an_unusable_tx_beamwidth_is_a_typed_config_error(bad: float) -> None:
    with pytest.raises(BeamConfigInvalid, match="tx_beamwidth_deg"):
        BeamConfig(3.0, bad)


@pytest.mark.parametrize(("range_m", "k"), [(0.0, 3.0), (-1.0, 3.0), (1.0e6, 0.0)])
def test_coverage_needs_a_positive_range_and_k(range_m: float, k: float) -> None:
    with pytest.raises(InvariantError):
        max_covered_sigma_m(BeamConfig(3.0, 3.0), range_m, k)


def test_the_cluster_squint_is_the_hex_spacing_of_the_coverage_radius() -> None:
    """DEC-029 rule 1: 2 / sqrt(3) x squint == the coverage radius, so the two never drift."""
    assert 2 / math.sqrt(3) * CLUSTER_SQUINT_BEAMWIDTHS == pytest.approx(
        CLUSTER_RADIUS_BEAMWIDTHS, abs=1e-15
    )
    assert round(CLUSTER_SQUINT_BEAMWIDTHS, 3) == 0.866
