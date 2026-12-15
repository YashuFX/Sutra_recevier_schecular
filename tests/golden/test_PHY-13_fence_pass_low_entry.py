"""PHY-13: ISS (T4) through the Sutra fence: low-elevation entry, azimuth-edge exit.

Golden source: loop_dev_plan/golden_tests/GT_PHYSICS.md (PHY-13): Sutra site 26.235936 N,
91.951668 E, h 112.59 m; fence az -60..+60 about north, el 10..70, range 0..2000 km (and the
scan limit 70 deg about the el 35.3 boresight); search 2014-01-21 03:40-03:50.
Expected: IN 03:44:01.829 (el 10.0000, az 309.064, range 1489.045 km); OUT 03:45:33.774
(az 300.000 = the -60 edge, el 24.156, range 900.481 km). Tolerance 10 ms, angles 0.01 deg,
range 0.05 km. Skyfield 1.55 builtin timescale (the goldens' own tool).
"""

from __future__ import annotations

import pytest
from tests.fixtures.orbits import orbit_of
from tests.fixtures.passes import SUTRA_RADAR, SUTRA_SITE, geometry_at, search
from tests.fixtures.timetext import iso_to_us

pytestmark = pytest.mark.gate("PHY-13")

EDGE_TOL_US = 10_000
ANGLE_TOL_DEG = 0.01
RANGE_TOL_KM = 0.05
IN_US = iso_to_us("2014-01-21T03:44:01.829Z")
OUT_US = iso_to_us("2014-01-21T03:45:33.774Z")


def test_phy_13_low_elevation_entry_and_azimuth_edge_exit() -> None:
    found = search(orbit_of("T4"), "2014-01-21T03:40:00Z", "2014-01-21T03:50:00Z", SUTRA_RADAR)
    (window,) = found.passes
    assert found.rejected == ()
    assert abs(window.aos_us - IN_US) <= EDGE_TOL_US
    assert abs(window.los_us - OUT_US) <= EDGE_TOL_US
    azimuth, elevation, range_km = geometry_at("T4", (window.aos_us, window.los_us), SUTRA_SITE)
    assert elevation[0] == pytest.approx(10.0, abs=ANGLE_TOL_DEG)
    assert azimuth[0] == pytest.approx(309.064, abs=ANGLE_TOL_DEG)
    assert range_km[0] == pytest.approx(1489.045, abs=RANGE_TOL_KM)
    assert azimuth[1] == pytest.approx(300.0, abs=ANGLE_TOL_DEG)  # the -60 deg edge about north
    assert elevation[1] == pytest.approx(24.156, abs=ANGLE_TOL_DEG)
    assert range_km[1] == pytest.approx(900.481, abs=RANGE_TOL_KM)
