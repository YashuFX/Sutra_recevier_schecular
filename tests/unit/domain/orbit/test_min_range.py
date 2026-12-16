"""`min_range_us`: the minimum range over the fence window, possibly at an edge (P04 D4, N-C6).

Physics F-05 / P3-N12: `PassWindow.tca_us` is the minimum off-boresight angle, so it is not where
the range is least. PHY-14 enters over the top edge and the range only grows (minimum at AOS,
440.929 km); PHY-13 leaves at the azimuth edge and the range only falls (minimum at LOS,
900.481 km). Tolerance 0.05 km, as the goldens. Real SGP4 chain (the golden tools).
"""

from __future__ import annotations

import numpy as np
import pytest
from tests.fixtures.orbits import orbit_of
from tests.fixtures.passes import SUTRA_RADAR, SUTRA_SITE, sampler_for, search

from srs.domain.orbit.pass_finder import TCA_RESOLUTION_US, PassWindow, min_range_us
from srs.domain.orbit.ports import SampleFn, TimesUs, TopoSamples

RANGE_TOL_KM = 0.05
EDGE_TOL_US = 1_000  # the search stops at 100 us; a range edge is flat to well under a metre


def _only_window(start: str, end: str) -> tuple[PassWindow, SampleFn]:
    (window,) = search(orbit_of("T4"), start, end, SUTRA_RADAR).passes
    return window, sampler_for(orbit_of("T4"), SUTRA_SITE)


def _range_km(sample: SampleFn, t_us: int) -> float:
    return float(sample(np.array([t_us], dtype=np.int64)).range_m[0]) / 1e3


def test_phy_14_the_minimum_range_is_the_aos_edge() -> None:
    window, sample = _only_window("2014-01-22T17:55:00Z", "2014-01-22T18:05:00Z")
    at_us = min_range_us(sample, window)
    assert at_us - window.aos_us <= EDGE_TOL_US
    assert _range_km(sample, at_us) == pytest.approx(440.929, abs=RANGE_TOL_KM)
    assert window.tca_us - window.aos_us > 10_000_000  # the TCA is elsewhere (off-boresight)


def test_phy_13_the_minimum_range_is_the_los_edge() -> None:
    window, sample = _only_window("2014-01-21T03:40:00Z", "2014-01-21T03:50:00Z")
    at_us = min_range_us(sample, window)
    assert window.los_us - at_us <= EDGE_TOL_US
    assert _range_km(sample, at_us) == pytest.approx(900.481, abs=RANGE_TOL_KM)


def test_an_interior_minimum_is_found_to_the_search_resolution() -> None:
    """A synthetic parabola of range with its least value inside the window, not at an edge."""
    least_us, aos_us, los_us = 1_800_000_123_456, 1_800_000_000_000, 1_800_000_200_000

    def curve(t_us: float) -> float:
        return 1.0e6 + 0.05 * ((t_us - least_us) / 1e3) ** 2

    def sample(times_us: TimesUs) -> TopoSamples:
        count = times_us.shape[0]
        enu = np.tile(np.array([0.0, 0.0, 1.0]), (count, 1))
        return TopoSamples(
            times_us, enu, np.array([curve(float(t)) for t in times_us]), np.zeros(count)
        )

    window = PassWindow(aos_us, least_us, los_us, 0.0, curve(aos_us), curve(los_us), False, False)
    assert abs(min_range_us(sample, window) - least_us) <= TCA_RESOLUTION_US
