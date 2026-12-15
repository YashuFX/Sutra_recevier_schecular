"""PHY-14: ISS (T4) through the Sutra fence: entry over the top (el_max) edge.

Golden source: loop_dev_plan/golden_tests/GT_PHYSICS.md (PHY-14): as PHY-13, search 2014-01-22
17:55-18:05. Expected: IN 17:59:41.517 (el 70.0000 top edge, az 26.457, range 440.929 km); OUT
18:02:41.742 (el 10.0000, az 40.344, range 1484.449 km). Tolerances as PHY-13.
Mutation: a fence without `el_max` (el_max 90, so no top limit) gives a different IN and must
fail the same assertions.
"""

from __future__ import annotations

from dataclasses import replace

import pytest
from tests.fixtures.orbits import orbit_of
from tests.fixtures.passes import SUTRA_FENCE, SUTRA_RADAR, SUTRA_SITE, geometry_at, search
from tests.fixtures.timetext import iso_to_us

from srs.domain.orbit.site import EL_MAX_DEG, RadarSite

pytestmark = pytest.mark.gate("PHY-14")

EDGE_TOL_US = 10_000
ANGLE_TOL_DEG = 0.01
RANGE_TOL_KM = 0.05
IN_US = iso_to_us("2014-01-22T17:59:41.517Z")
OUT_US = iso_to_us("2014-01-22T18:02:41.742Z")


def check_top_entry(radar: RadarSite) -> None:
    """The PHY-14 assertions for a given fence; they raise AssertionError on a mismatch."""
    found = search(orbit_of("T4"), "2014-01-22T17:55:00Z", "2014-01-22T18:05:00Z", radar)
    assert len(found.passes) == 1
    window = found.passes[0]
    assert abs(window.aos_us - IN_US) <= EDGE_TOL_US
    assert abs(window.los_us - OUT_US) <= EDGE_TOL_US
    azimuth, elevation, range_km = geometry_at("T4", (window.aos_us, window.los_us), SUTRA_SITE)
    assert elevation[0] == pytest.approx(70.0, abs=ANGLE_TOL_DEG)  # the el_max edge
    assert azimuth[0] == pytest.approx(26.457, abs=ANGLE_TOL_DEG)
    assert range_km[0] == pytest.approx(440.929, abs=RANGE_TOL_KM)
    assert elevation[1] == pytest.approx(10.0, abs=ANGLE_TOL_DEG)
    assert azimuth[1] == pytest.approx(40.344, abs=ANGLE_TOL_DEG)
    assert range_km[1] == pytest.approx(1484.449, abs=RANGE_TOL_KM)


def test_phy_14_entry_over_the_top_edge() -> None:
    check_top_entry(SUTRA_RADAR)


def test_phy_14_mutation_a_fence_without_el_max_must_fail() -> None:
    no_top_limit = RadarSite(SUTRA_SITE, replace(SUTRA_FENCE, el_max_deg=EL_MAX_DEG))
    with pytest.raises(AssertionError):
        check_top_entry(no_top_limit)
