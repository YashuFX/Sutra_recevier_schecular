"""The Skyfield adapter: shapes, units, analytic range rate, batch behaviour, port fit, errors.

Ported from DATS_Samay_Scheduler/backend/tests/unit/orbit/test_skyfield_propagator.py (RULES R1.6)
without the Sun test, plus the propagator half of Samay's G-03 (an SGP4 error 4 surfaces as
`OrbitError(4)` and the next satellite is unaffected) and Samay's G-05 (ENU frames at the golden
instant against tool B).
"""

from __future__ import annotations

import numpy as np
import pytest
from tests.fixtures.independent_frames import DUT1_2006_S, Frame, angle_between_deg, independent_enu
from tests.fixtures.orbits import orbit_of, vallado_cases
from tests.fixtures.timetext import iso_to_us

from srs.adapters.orbit.skyfield_propagator import (
    TIME_CACHE_MIN_POINTS,
    TIME_CACHE_SIZE,
    SkyfieldPropagator,
    enu_from_alt_az,
)
from srs.domain.orbit.elements import OrbitElementSet, tle_checksum
from srs.domain.orbit.errors import OrbitError
from srs.domain.orbit.ports import Propagator
from srs.domain.orbit.site import Site
from srs.domain.time.units import US_PER_MINUTE, US_PER_SECOND

SITE = Site(13.0389, 77.5124, 920.0)  # ASSUMPTION: ISTRAC-like (GT_PHYSICS.md)
TCA_T5 = iso_to_us("2026-11-03T07:33:46.967Z")
# G-05 (Samay GT_CORE): 28057 at the unrounded TCA 05:06:02.2083, ENU and an independent chain.
G05_TIME = "2006-06-28T05:06:02.208300Z"
G05_ENU = (0.129970, -0.028258, 0.991115)
G05_ENU_TOL = 2e-6
G05_EL_DEG = 82.3566
G05_AZ_DEG = 102.2664
G05_ANGLE_TOL_DEG = 0.05
UNIT_TOL = 1e-12
T5_RANGE_AT_TCA_M = 551_178.0
T5_RANGE_TOL_M = 5.0
RANGE_RATE_TOL_MPS = 0.01
HALF_DIFFERENCE_S = 0.1


def grid(start_us: int, count: int, step_s: float) -> np.ndarray:
    return start_us + (np.arange(count) * step_s * US_PER_SECOND).astype(np.int64)


def test_it_satisfies_the_port() -> None:
    propagator: Propagator = SkyfieldPropagator()
    assert propagator.sample(orbit_of("T5"), SITE, grid(TCA_T5, 3, 1.0)).enu.shape == (3, 3)


def test_samples_are_unit_vectors_with_matching_shapes_and_the_given_times() -> None:
    times = grid(TCA_T5 - 60 * US_PER_SECOND, 121, 1.0)
    samples = SkyfieldPropagator().sample(orbit_of("T5"), SITE, times)
    assert np.array_equal(samples.t_us, times)
    assert np.abs(np.linalg.norm(samples.enu, axis=1) - 1.0).max() < UNIT_TOL
    assert samples.range_m.shape == samples.range_rate_mps.shape == (121,)


def test_overhead_pass_has_the_expected_geometry() -> None:
    samples = SkyfieldPropagator().sample(orbit_of("T5"), SITE, grid(TCA_T5, 1, 1.0))
    assert np.degrees(np.arcsin(samples.enu[0, 2])) > 89.9
    assert samples.range_m[0] == pytest.approx(T5_RANGE_AT_TCA_M, abs=T5_RANGE_TOL_M)


def test_range_rate_is_analytic_and_matches_a_central_difference() -> None:
    times = grid(TCA_T5 - 40 * US_PER_SECOND, 5, 20.0)
    propagator = SkyfieldPropagator()
    samples = propagator.sample(orbit_of("T5"), SITE, times)
    step_us = round(HALF_DIFFERENCE_S * US_PER_SECOND)
    ahead = propagator.sample(orbit_of("T5"), SITE, times + step_us).range_m
    behind = propagator.sample(orbit_of("T5"), SITE, times - step_us).range_m
    finite = (ahead - behind) / (2 * HALF_DIFFERENCE_S)
    assert np.abs(samples.range_rate_mps - finite).max() < RANGE_RATE_TOL_MPS


def test_range_rate_sign_closing_then_opening() -> None:
    samples = SkyfieldPropagator().sample(
        orbit_of("T5"), SITE, grid(TCA_T5 - 40 * US_PER_SECOND, 81, 1.0)
    )
    assert samples.range_rate_mps[0] < 0.0 < samples.range_rate_mps[-1]


def test_a_single_time_and_an_empty_grid_work() -> None:
    propagator = SkyfieldPropagator()
    assert propagator.sample(orbit_of("T5"), SITE, grid(TCA_T5, 1, 1.0)).enu.shape == (1, 3)
    assert propagator.sample(orbit_of("T5"), SITE, np.array([], dtype=np.int64)).enu.shape == (0, 3)


def test_enu_from_alt_az_axes() -> None:
    enu = enu_from_alt_az(np.radians([0.0, 0.0, 90.0]), np.radians([0.0, 90.0, 0.0]))
    assert np.allclose(enu, [[0, 1, 0], [1, 0, 0], [0, 0, 1]], atol=UNIT_TOL)


def test_a_repeated_day_grid_is_served_from_the_time_cache_with_identical_results() -> None:
    """Many satellites share one Skyfield Time per grid; the answer must not change."""
    propagator = SkyfieldPropagator()
    orbit = orbit_of("T5")
    base = 1_793_600_000_000_000
    day_grid = base + np.arange(TIME_CACHE_MIN_POINTS, dtype=np.int64) * 5 * US_PER_SECOND
    first = propagator.sample(orbit, SITE, day_grid)
    second = propagator.sample(orbit, SITE, day_grid)
    assert np.array_equal(first.enu, second.enu)
    assert np.array_equal(first.range_rate_mps, second.range_rate_mps)
    for shift in range(1, TIME_CACHE_SIZE + 3):  # more distinct large grids than the cache holds
        propagator.sample(orbit, SITE, day_grid + shift)
    assert np.array_equal(propagator.sample(orbit, SITE, day_grid).enu, first.enu)
    propagator.sample(orbit, SITE, day_grid[:5])  # small grids bypass the cache


def test_an_sgp4_error_surfaces_with_its_code_and_the_next_satellite_is_unaffected() -> None:
    """Samay G-03 (propagator half): 33333 fails with error 4 at 25 min after its epoch."""
    case = next(c for c in vallado_cases() if c.norad == "33333")
    line1, line2 = case.line1[:68], case.line2[:68]  # the case carries no valid checksum
    bad = OrbitElementSet.from_lines(
        line1 + str(tle_checksum(line1)), line2 + str(tle_checksum(line2)), "golden", 0
    )
    good = orbit_of("T3")
    propagator = SkyfieldPropagator()
    with pytest.raises(OrbitError) as raised:
        propagator.sample(bad, SITE, np.array([bad.epoch_us + 25 * US_PER_MINUTE], dtype=np.int64))
    assert raised.value.code == 4
    assert np.isfinite(propagator.sample(good, SITE, np.array([good.epoch_us])).enu).all()


def sample_g05() -> np.ndarray:
    times = np.array([iso_to_us(G05_TIME)], dtype=np.int64)
    return np.asarray(SkyfieldPropagator().sample(orbit_of("T3"), SITE, times).enu[0])


def test_g05_enu_matches_the_golden_vector_and_angles() -> None:
    enu = sample_g05()
    assert enu == pytest.approx(G05_ENU, abs=G05_ENU_TOL)
    assert np.degrees(np.arcsin(enu[2])) == pytest.approx(G05_EL_DEG, abs=np.degrees(G05_ENU_TOL))
    assert np.degrees(np.arctan2(enu[0], enu[1])) == pytest.approx(
        G05_AZ_DEG, abs=np.degrees(G05_ENU_TOL / np.cos(np.radians(G05_EL_DEG)))
    )


def test_g05_independent_chain_agrees_within_0_05_degrees() -> None:
    reference = independent_enu(
        orbit_of("T3"), SITE, iso_to_us(G05_TIME), Frame(dut1_s=DUT1_2006_S)
    )
    assert angle_between_deg(sample_g05(), reference) <= G05_ANGLE_TOL_DEG
