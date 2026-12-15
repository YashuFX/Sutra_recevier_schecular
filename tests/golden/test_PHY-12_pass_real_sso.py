"""PHY-12: real SSO pass of T3 (cross-panel). Golden source: GT_PHYSICS.md (PHY-12).

Ported from DATS_Samay_Scheduler/tests/golden/test_PHY-12_pass_real_sso.py (RULES R1.6). Samay
test site and the zenith cone as the fence box (see PHY-10); the min off-zenith angle and the
azimuth at TCA are Samay's asserts.
"""

from __future__ import annotations

import pytest
from tests.fixtures.passes import assert_times, geometry_at, only_pass

pytestmark = pytest.mark.gate("PHY-12")


def test_phy_12_real_sso() -> None:
    window = only_pass("T3", "2006-06-28T05:00:00Z", "2006-06-28T05:15:00Z")
    assert_times(
        window,
        "2006-06-28T05:05:05.675",
        "2006-06-28T05:06:02.208",
        "2006-06-28T05:06:58.736",
        113.062,
    )
    assert window.min_off_boresight_deg == pytest.approx(7.6434, abs=0.001)
    azimuth, _, _ = geometry_at("T3", (window.tca_us,))
    assert azimuth[0] == pytest.approx(102.266, abs=0.01)
