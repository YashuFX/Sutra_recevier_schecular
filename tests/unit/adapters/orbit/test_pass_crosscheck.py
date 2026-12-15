"""Product pass times against tool B (sgp4 + GMST-82 + WGS-84, own scan, fence test and bisection).

Ported from DATS_Samay_Scheduler/backend/tests/unit/orbit/test_pass_crosscheck.py (RULES R1.6).
The product runs Skyfield; tool B shares nothing with it. Tolerance max(10 ms, 0.01 deg / rate)
from GT_PHYSICS.md (the grazing T8 pass moves at 0.054 deg/s: 0.19 s). Cases 1-5 are Samay's
zenith box; the last two are the Sutra fence of PHY-13 / PHY-14, where the edge is an elevation
or azimuth limit instead of the scan limit.
"""

from __future__ import annotations

import pytest
from tests.fixtures.independent_frames import DUT1_2006_S, DUT1_2014_S, DUT1_2026_S, Frame
from tests.fixtures.independent_passes import independent_pass
from tests.fixtures.orbits import orbit_of
from tests.fixtures.passes import SUTRA_RADAR, zenith_radar
from tests.fixtures.passes import search as product_search
from tests.fixtures.timetext import iso_to_us

from srs.domain.orbit.site import RadarSite

EDGE_TOL_US = 10_000
GRAZING_TOL_US = 190_000
TCA_TOL_US = 50_000
ZENITH = zenith_radar()
CASES = [
    ("T3", "2006-06-28T05:00:00Z", "2006-06-28T05:15:00Z", DUT1_2006_S, EDGE_TOL_US, ZENITH),
    ("T4", "2014-01-21T05:00:00Z", "2014-01-21T06:00:00Z", DUT1_2014_S, EDGE_TOL_US, ZENITH),
    ("T5", "2026-11-03T07:20:00Z", "2026-11-03T07:50:00Z", DUT1_2026_S, EDGE_TOL_US, ZENITH),
    ("T6", "2026-11-03T16:10:00Z", "2026-11-03T16:16:00Z", DUT1_2026_S, EDGE_TOL_US, ZENITH),
    ("T8", "2026-11-03T16:10:00Z", "2026-11-03T16:16:00Z", DUT1_2026_S, GRAZING_TOL_US, ZENITH),
    ("T4", "2014-01-21T03:40:00Z", "2014-01-21T03:50:00Z", DUT1_2014_S, EDGE_TOL_US, SUTRA_RADAR),
    ("T4", "2014-01-22T17:55:00Z", "2014-01-22T18:05:00Z", DUT1_2014_S, EDGE_TOL_US, SUTRA_RADAR),
]
IDS = ["T3", "T4", "T5", "T6", "T8-grazing", "T4-sutra-low-entry", "T4-sutra-top-entry"]


@pytest.mark.parametrize(
    ("name", "start", "end", "dut1_s", "tolerance_us", "radar"), CASES, ids=IDS
)
def test_product_matches_tool_b(
    name: str, start: str, end: str, dut1_s: float, tolerance_us: int, radar: RadarSite
) -> None:
    orbit = orbit_of(name)
    window = (iso_to_us(start), iso_to_us(end))
    aos, tca, los, minimum = independent_pass(orbit, radar.site, window, radar.fence, Frame(dut1_s))
    found = product_search(orbit, start, end, radar)
    # T8 is shorter than T_min: the product lists it as a SHORT_PASS reject
    product = found.rejected[0].window if name == "T8" else found.passes[0]
    assert abs(product.aos_us - aos) <= tolerance_us
    assert abs(product.los_us - los) <= tolerance_us
    assert abs(product.tca_us - tca) <= TCA_TOL_US
    assert product.min_off_boresight_deg == pytest.approx(minimum, abs=0.001)
