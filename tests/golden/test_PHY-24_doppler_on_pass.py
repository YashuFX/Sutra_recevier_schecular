"""PHY-24: two-way Doppler and range on a pass. Golden source: GT_PHYSICS.md (PHY-24).

T5 at AOS 2026-11-03 07:33:05.996, carrier 1 GHz (test value, Q-band): range rate -3.52944 km/s,
f_D +23545.9 Hz (tolerance 20 Hz, twice Samay's one-way 10 Hz), range 628.217 km (tolerance
0.05 km). Skyfield 1.55, 2026-12-14. Also checked at the AOS the product pass finder returns.
"""

from __future__ import annotations

import pytest
from tests.fixtures.orbits import orbit_of
from tests.fixtures.passes import SITE, only_pass
from tests.fixtures.timetext import iso_to_us

from srs.adapters.orbit.skyfield_propagator import SkyfieldPropagator
from srs.domain.orbit import radar

pytestmark = pytest.mark.gate("PHY-24")

CARRIER_HZ = 1_000_000_000
AOS_US = iso_to_us("2026-11-03T07:33:05.996Z")
RANGE_RATE_MPS = -3529.44
EXPECTED_DOPPLER_HZ = 23545.9
DOPPLER_TOL_HZ = 20.0
EXPECTED_RANGE_KM = 628.217
RANGE_TOL_KM = 0.05
RATE_TOL_MPS = 0.01  # GT states the rate to 0.01 m/s (-3.52944 km/s)


def test_phy_24_two_way_doppler_at_the_aos() -> None:
    state = radar.pointing_at_time(SkyfieldPropagator(), orbit_of("T5"), SITE, AOS_US)
    doppler = radar.doppler_two_way_hz(CARRIER_HZ, state.range_rate_mps)
    assert state.range_rate_mps == pytest.approx(RANGE_RATE_MPS, abs=RATE_TOL_MPS)
    assert doppler == pytest.approx(EXPECTED_DOPPLER_HZ, abs=DOPPLER_TOL_HZ)
    assert state.range_m / 1e3 == pytest.approx(EXPECTED_RANGE_KM, abs=RANGE_TOL_KM)


def test_phy_24_the_same_at_the_aos_the_pass_finder_returns() -> None:
    window = only_pass("T5", "2026-11-03T07:20:00Z", "2026-11-03T07:50:00Z")
    state = radar.pointing_at_time(SkyfieldPropagator(), orbit_of("T5"), SITE, window.aos_us)
    doppler = radar.doppler_two_way_hz(CARRIER_HZ, state.range_rate_mps)
    assert doppler == pytest.approx(EXPECTED_DOPPLER_HZ, abs=DOPPLER_TOL_HZ)
    assert state.range_m / 1e3 == pytest.approx(EXPECTED_RANGE_KM, abs=RANGE_TOL_KM)


def test_phy_24_closing_before_tca_opening_after() -> None:
    propagator, orbit = SkyfieldPropagator(), orbit_of("T5")
    window = only_pass("T5", "2026-11-03T07:20:00Z", "2026-11-03T07:50:00Z")
    rising = radar.pointing_at_time(propagator, orbit, SITE, window.aos_us)
    setting = radar.pointing_at_time(propagator, orbit, SITE, window.los_us)
    assert radar.doppler_two_way_hz(CARRIER_HZ, rising.range_rate_mps) > 0.0
    assert radar.doppler_two_way_hz(CARRIER_HZ, setting.range_rate_mps) < 0.0
