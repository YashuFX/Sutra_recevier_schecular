"""Pass-search helpers for the golden tests: the two sites, their fence boxes and the searches.

Ported from DATS_Samay_Scheduler/tests/fixtures/passes.py (RULES R1.6), moved to the fence box
(DEC-020). Two sites, both passed in as test configuration, never as product defaults:
- the Samay test site (13.0389 N, 77.5124 E, 920 m, ASSUMPTION Q-site) for PHY-10..12, with the
  zenith cone of 30 deg written as the box az -180..180, el 60..90 and scan limit 30 about zenith;
- the Sutra site and fence (DEC-020, GT PHY-13/14), the same numbers as `srs.core.settings`.
"""

from __future__ import annotations

import numpy as np
from tests.fixtures.orbits import orbit_of
from tests.fixtures.timetext import iso_to_us, us_to_iso

from srs.adapters.orbit.skyfield_propagator import SkyfieldPropagator
from srs.domain.orbit import visibility
from srs.domain.orbit.elements import OrbitElementSet
from srs.domain.orbit.pass_finder import PassSearch, PassWindow, find_passes
from srs.domain.orbit.ports import FloatArray, SampleFn, propagator_sampler
from srs.domain.orbit.site import DEFAULT_T_MIN_S, Fence, RadarSite, Site

SITE = Site(13.0389, 77.5124, 920.0)  # ASSUMPTION: ISTRAC Bengaluru-like (GT_PHYSICS.md)
US_PER_DAY = 86_400_000_000
NEAR_ZENITH_DEG = 10.0
ZENITH_CONE_DEG = 30.0  # Samay's cone half angle
ZENITH_BOX_EL_MIN_DEG = 60.0  # 90 - 30: the cone as a box (GT_PHYSICS "Fence model")


def zenith_fence(scan_limit_deg: float = ZENITH_CONE_DEG) -> Fence:
    """Samay's zenith cone as the fence box: az full, el 60..90, no range limit, scan limit."""
    return Fence(
        boresight_az_deg=0.0,
        boresight_el_deg=90.0,
        az_min_deg=-180.0,
        az_max_deg=180.0,
        el_min_deg=ZENITH_BOX_EL_MIN_DEG,
        el_max_deg=90.0,
        range_min_km=0.0,
        range_max_km=None,
        scan_limit_deg=scan_limit_deg,
    )


def zenith_radar(
    scan_limit_deg: float = ZENITH_CONE_DEG, t_min_s: int = DEFAULT_T_MIN_S
) -> RadarSite:
    return RadarSite(SITE, zenith_fence(scan_limit_deg), t_min_s)


# GT_PHYSICS PHY-13/14: ISS through the Sutra fence (the values of ARCHITECTURE section 8).
SUTRA_SITE = Site(26.235936, 91.951668, 112.59)
SUTRA_FENCE = Fence(
    boresight_az_deg=0.0,
    boresight_el_deg=35.3,
    az_min_deg=-60.0,
    az_max_deg=60.0,
    el_min_deg=10.0,
    el_max_deg=70.0,
    range_min_km=0.0,
    range_max_km=2000.0,
    scan_limit_deg=70.0,
)
SUTRA_RADAR = RadarSite(SUTRA_SITE, SUTRA_FENCE)


def sampler_for(orbit: OrbitElementSet, site: Site) -> SampleFn:
    """Topocentric sampler of `orbit` through the real Skyfield chain."""
    return propagator_sampler(SkyfieldPropagator(), orbit, site)


def search_us(
    orbit: OrbitElementSet, start_us: int, end_us: int, radar: RadarSite | None = None
) -> PassSearch:
    """Passes of `orbit` in [start, end) through the real Skyfield chain (zenith box default)."""
    radar = radar if radar is not None else zenith_radar()
    return find_passes(sampler_for(orbit, radar.site), radar, start_us, end_us)


def search(
    orbit: OrbitElementSet, start: str, end: str, radar: RadarSite | None = None
) -> PassSearch:
    return search_us(orbit, iso_to_us(start), iso_to_us(end), radar)


EDGE_TOL_US = 10_000  # PHY-10 AOS/LOS tolerance
TCA_TOL_US = 50_000  # PHY-10 TCA tolerance


def only_pass(name: str, start: str, end: str) -> PassWindow:
    """The single zenith-box pass of golden fixture `name` in the window."""
    (window,) = search(orbit_of(name), start, end).passes
    return window


def assert_times(window: PassWindow, aos: str, tca: str, los: str, duration_s: float) -> None:
    """AOS/LOS within 10 ms, TCA within 50 ms, duration within 2 x the edge tolerance."""
    assert abs(window.aos_us - iso_to_us(aos + "Z")) <= EDGE_TOL_US, us_to_iso(window.aos_us)
    assert abs(window.tca_us - iso_to_us(tca + "Z")) <= TCA_TOL_US, us_to_iso(window.tca_us)
    assert abs(window.los_us - iso_to_us(los + "Z")) <= EDGE_TOL_US, us_to_iso(window.los_us)
    assert abs(window.duration_us / 1e6 - duration_s) <= 2 * EDGE_TOL_US / 1e6


def geometry_at(
    name: str, instants_us: tuple[int, ...], site: Site = SITE
) -> tuple[FloatArray, FloatArray, FloatArray]:
    """Azimuth deg, elevation deg and range km of fixture `name` at the instants."""
    times = np.array(instants_us, dtype=np.int64)
    samples = SkyfieldPropagator().sample(orbit_of(name), site, times)
    azimuth, elevation = visibility.azimuth_elevation_deg(samples.enu)  # via the module: T5 mutants
    return azimuth, elevation, samples.range_m / 1e3
