"""Range rate of T5 at the PHY-24 AOS (P03 D2, P02-R1-F09, DEC-022).

GT_PHYSICS PHY-24 states -3.52944 km/s without a tolerance and is not edited (R5.2): the golden
test asserts f_D and range only. The rate is kept here as a regression test at the 0.01 m/s the
last printed digit implies (measured error 0.0027 m/s, Skyfield 1.55, 2026-12-14). It is not a gate
test: a legitimate IERS / polar-motion update may move it.
"""

from __future__ import annotations

import pytest
from tests.fixtures.orbits import orbit_of
from tests.fixtures.passes import SITE
from tests.fixtures.timetext import iso_to_us

from srs.adapters.orbit.skyfield_propagator import SkyfieldPropagator
from srs.domain.orbit import radar

AOS_US = iso_to_us("2026-11-03T07:33:05.996Z")
RANGE_RATE_MPS = -3529.44
RATE_TOL_MPS = 0.01


def test_range_rate_of_t5_at_the_golden_aos() -> None:
    state = radar.pointing_at_time(SkyfieldPropagator(), orbit_of("T5"), SITE, AOS_US)
    assert state.range_rate_mps == pytest.approx(RANGE_RATE_MPS, abs=RATE_TOL_MPS)
