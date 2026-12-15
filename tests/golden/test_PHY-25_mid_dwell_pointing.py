"""PHY-25: mid-dwell pointing. Golden source: GT_PHYSICS.md (PHY-25).

T5, look t_start = TCA - 66650 us (TCA = 07:33:46.967), dwell 133300 us: `pointing_at` gives
el 89.9622 deg, az 257.39 deg (the TCA direction); tolerance: angle <= 0.01 deg. Mutations
(P02 T5, each replaces a **product** function and must fail the same assertions, N4):
- start-of-dwell pointing is 0.0531 deg off;
- azimuth and elevation swapped.
Odd dwells (N6): the middle is `t_start + dwell // 2`, floor.
"""

from __future__ import annotations

import math

import numpy as np
import pytest
from tests.fixtures.orbits import orbit_of
from tests.fixtures.passes import SITE
from tests.fixtures.timetext import iso_to_us

from srs.adapters.orbit.skyfield_propagator import SkyfieldPropagator
from srs.domain.errors import InvariantError
from srs.domain.orbit import radar, visibility
from srs.domain.orbit.ports import FloatArray
from srs.domain.orbit.radar import Pointing

pytestmark = pytest.mark.gate("PHY-25")

TCA_US = iso_to_us("2026-11-03T07:33:46.967Z")
DWELL_US = 133_300
T_START_US = TCA_US - 66_650
EXPECTED_EL_DEG = 89.9622
EXPECTED_AZ_DEG = 257.39
ANGLE_TOL_DEG = 0.01
START_OF_DWELL_OFFSET_DEG = 0.0531  # GT: the start-of-dwell pointing error at this look


def _direction(azimuth_deg: float, elevation_deg: float) -> FloatArray:
    az, el = math.radians(azimuth_deg), math.radians(elevation_deg)
    return np.array([math.cos(el) * math.sin(az), math.cos(el) * math.cos(az), math.sin(el)])


def angle_deg(
    first: Pointing | tuple[float, float], second: Pointing | tuple[float, float]
) -> float:
    """Angle between two (azimuth, elevation) directions, atan2 form (accurate near zero)."""
    one, two = (_direction(*_az_el(first)), _direction(*_az_el(second)))
    return math.degrees(math.atan2(float(np.linalg.norm(np.cross(one, two))), float(one @ two)))


def _az_el(direction: Pointing | tuple[float, float]) -> tuple[float, float]:
    if isinstance(direction, Pointing):
        return direction.azimuth_deg, direction.elevation_deg
    return direction


def check_mid_dwell_pointing() -> None:
    """The PHY-25 assertions against the product `pointing_at`; AssertionError on a mismatch."""
    point = radar.pointing_at(SkyfieldPropagator(), orbit_of("T5"), SITE, T_START_US, DWELL_US)
    assert point.elevation_deg == pytest.approx(EXPECTED_EL_DEG, abs=ANGLE_TOL_DEG)
    # No raw azimuth check (Physics F-01): at el 89.9622 deg the azimuth is ill-conditioned, 0.01
    # deg of azimuth is 6.6e-6 deg of real angle; the GT criterion is the angle, asserted here.
    assert angle_deg(point, (EXPECTED_AZ_DEG, EXPECTED_EL_DEG)) <= ANGLE_TOL_DEG


def test_phy_25_pointing_is_the_tca_direction() -> None:
    check_mid_dwell_pointing()
    assert radar.mid_dwell_us(T_START_US, DWELL_US) == TCA_US


def test_phy_25_mutation_start_of_dwell_pointing_must_fail(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(radar, "mid_dwell_us", lambda t_start_us, dwell_us: t_start_us)
    with pytest.raises(AssertionError):
        check_mid_dwell_pointing()


def test_phy_25_the_start_of_dwell_offset_is_the_golden_value() -> None:
    """GT: start-of-dwell is 0.0531 deg off the TCA direction (angle between the two vectors)."""
    start = radar.pointing_at_time(SkyfieldPropagator(), orbit_of("T5"), SITE, T_START_US)
    mid = radar.pointing_at_time(SkyfieldPropagator(), orbit_of("T5"), SITE, TCA_US)
    assert angle_deg(start, mid) == pytest.approx(START_OF_DWELL_OFFSET_DEG, abs=ANGLE_TOL_DEG)


def test_phy_25_mutation_swapped_azimuth_and_elevation_must_fail(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    original = visibility.azimuth_elevation_deg

    def swapped(enu: FloatArray) -> tuple[FloatArray, FloatArray]:
        azimuth, elevation = original(enu)
        return elevation, azimuth

    monkeypatch.setattr(visibility, "azimuth_elevation_deg", swapped)
    with pytest.raises(AssertionError):
        check_mid_dwell_pointing()


@pytest.mark.parametrize(
    ("dwell_us", "offset_us"), [(133_300, 66_650), (133_301, 66_650), (1, 0), (2, 1), (3, 1)]
)
def test_phy_25_the_middle_of_an_odd_dwell_is_floored(dwell_us: int, offset_us: int) -> None:
    assert radar.mid_dwell_us(1_000, dwell_us) == 1_000 + offset_us


def test_phy_25_a_dwell_that_is_not_positive_is_refused() -> None:
    with pytest.raises(InvariantError):
        radar.mid_dwell_us(0, 0)
