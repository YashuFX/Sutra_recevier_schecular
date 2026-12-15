"""PHY-10: 550 km overhead pass of T5. Golden source: GT_PHYSICS.md (PHY-10).

Ported from DATS_Samay_Scheduler/tests/golden/test_PHY-10_pass_550km_overhead.py (RULES R1.6).
The Samay test site with its zenith cone written as the fence box (az -180..180, el 60..90,
no range limit, scan limit 30 about zenith). GT PHY-10 itself has times and max elevation only;
the azimuth at AOS and the range at AOS are Samay's extra asserts (P01 PHASE-CHECK N3): they are
what catches swapped az/el, together with PHY-25.
"""

from __future__ import annotations

import pytest
from tests.fixtures.passes import assert_times, geometry_at, only_pass

from srs.domain.orbit import visibility
from srs.domain.orbit.pass_finder import PassWindow
from srs.domain.orbit.ports import FloatArray

pytestmark = pytest.mark.gate("PHY-10")


def check_aos_and_tca_geometry(window: PassWindow) -> None:
    """The elevation, azimuth and range assertions; AssertionError on a mismatch."""
    azimuth, elevation, range_km = geometry_at("T5", (window.aos_us, window.tca_us))
    assert elevation[1] == pytest.approx(89.9622, abs=0.01)  # GT tolerance: el +-0.01 deg
    assert azimuth[0] == pytest.approx(168.60, abs=0.01)  # N3: Samay extra assert
    assert range_km[0] == pytest.approx(628.214, abs=0.01)  # N3: Samay extra assert


def test_phy_10_overhead_550_km() -> None:
    window = only_pass("T5", "2026-11-03T07:20:00Z", "2026-11-03T07:50:00Z")
    assert_times(
        window,
        "2026-11-03T07:33:05.996",
        "2026-11-03T07:33:46.967",
        "2026-11-03T07:34:27.939",
        81.943,
    )
    check_aos_and_tca_geometry(window)


def test_phy_10_mutation_swapped_azimuth_and_elevation_must_fail(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """P02 T5: the product az/el function with its outputs swapped fails the same assertions."""
    window = only_pass("T5", "2026-11-03T07:20:00Z", "2026-11-03T07:50:00Z")
    original = visibility.azimuth_elevation_deg

    def swapped(enu: FloatArray) -> tuple[FloatArray, FloatArray]:
        azimuth, elevation = original(enu)
        return elevation, azimuth

    monkeypatch.setattr(visibility, "azimuth_elevation_deg", swapped)
    with pytest.raises(AssertionError):
        check_aos_and_tca_geometry(window)
