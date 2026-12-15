"""The Physics synthetic case of P02 F-04: a pass window that spans a 1.6 s out-of-fence graze.

A 400 km, i 51.6 deg, RAAN 340.0 deg circular orbit (synthetic NORAD 91100, epoch day 26306.0,
mean motion for a 400 km circle) through the Sutra fence. On 2026-11-02 the product finder returns
ONE window, 15:10:52.915 to 15:14:10.622, although the target rises to el 70.015 deg (0.015 deg
over el_max) for about 1.6 s near its culmination (Physics sign-off P02, F-04). The TLE is written
out in full so the case does not depend on a generator.
"""

from __future__ import annotations

from tests.fixtures.passes import SUTRA_RADAR, sampler_for
from tests.fixtures.timetext import iso_to_us

from srs.domain.orbit.elements import OrbitElementSet
from srs.domain.orbit.ports import SampleFn

LINE1 = "1 91100U 26999A   26306.00000000  .00000000  00000-0  00000-0 0  9993"
LINE2 = "2 91100  51.6000 340.0000 0001000  90.0000   0.0000 15.55740824    14"
SEARCH_START = "2026-11-02T15:00:00Z"
SEARCH_END = "2026-11-02T15:30:00Z"
AOS_US = iso_to_us("2026-11-02T15:10:52.915Z")
LOS_US = iso_to_us("2026-11-02T15:14:10.622Z")
GRAZE_START_US = iso_to_us("2026-11-02T15:10:56.375Z")  # first out-of-fence 10 ms sample
GRAZE_END_US = iso_to_us("2026-11-02T15:10:57.935Z")  # last out-of-fence 10 ms sample


def graze_orbit() -> OrbitElementSet:
    return OrbitElementSet.from_lines(LINE1, LINE2, source="synthetic", ingested_at_us=0)


def graze_sampler() -> SampleFn:
    return sampler_for(graze_orbit(), SUTRA_RADAR.site)
