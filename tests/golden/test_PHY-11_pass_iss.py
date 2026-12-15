"""PHY-11: ISS pass of T4 on 2014-01-21. Golden source: GT_PHYSICS.md (PHY-11).

Ported from DATS_Samay_Scheduler/tests/golden/test_PHY-11_pass_iss.py (RULES R1.6). Samay test
site and the zenith cone as the fence box (see PHY-10); the az / range asserts are Samay's.
"""

from __future__ import annotations

import pytest
from tests.fixtures.passes import assert_times, geometry_at, only_pass

pytestmark = pytest.mark.gate("PHY-11")


def test_phy_11_iss() -> None:
    window = only_pass("T4", "2014-01-21T05:00:00Z", "2014-01-21T06:00:00Z")
    assert_times(
        window,
        "2014-01-21T05:23:55.402",
        "2014-01-21T05:24:21.494",
        "2014-01-21T05:24:47.593",
        52.191,
    )
    azimuth, elevation, range_km = geometry_at("T4", (window.aos_us, window.tca_us))
    assert elevation[1] == pytest.approx(71.2575, abs=0.01)  # GT tolerance: el +-0.01 deg
    assert azimuth[0] == pytest.approx(287.450, abs=0.01)
    assert range_km[0] == pytest.approx(476.643, abs=0.01)
