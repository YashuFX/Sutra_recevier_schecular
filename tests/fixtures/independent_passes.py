"""Tool B pass times: sgp4 + GMST-82 + WGS-84 with its own scan, fence test and bisection.

Ported from DATS_Samay_Scheduler/tests/fixtures/independent_passes.py (RULES R1.6), moved from
the zenith cone to the fence box (DEC-020). Shares nothing with the product's pass finder,
visibility code or Skyfield chain: a 1 s scan, its own box test written with `math`, a
whole-ms bisection written separately, and a 1 ms brute-force minimum for TCA.
"""

from __future__ import annotations

import math

import numpy as np
from numpy.typing import NDArray
from tests.fixtures.independent_frames import Frame, independent_enu_range

from srs.domain.orbit.elements import OrbitElementSet
from srs.domain.orbit.site import Fence, Site

US_PER_S = 1_000_000
US_PER_MS = 1_000
TCA_SEARCH_S = 2
M_PER_KM = 1_000.0
HALF_TURN_DEG = 180.0
FULL_TURN_DEG = 360.0


def _off_boresight_deg(enu: NDArray[np.float64], fence: Fence) -> float:
    cosine = float(np.dot(enu, np.array(fence.boresight_enu)))
    return math.degrees(math.acos(max(-1.0, min(1.0, cosine))))


def _in_fence(enu: NDArray[np.float64], range_m: float, fence: Fence) -> bool:
    azimuth = math.degrees(math.atan2(float(enu[0]), float(enu[1]))) % FULL_TURN_DEG
    elevation = math.degrees(math.asin(max(-1.0, min(1.0, float(enu[2])))))
    relative = (azimuth - fence.boresight_az_deg + HALF_TURN_DEG) % FULL_TURN_DEG - HALF_TURN_DEG
    return (
        fence.az_min_deg <= relative <= fence.az_max_deg
        and fence.el_min_deg <= elevation <= fence.el_max_deg
        and range_m >= fence.range_min_km * M_PER_KM
        and (fence.range_max_km is None or range_m <= fence.range_max_km * M_PER_KM)
        and _off_boresight_deg(enu, fence) <= fence.scan_limit_deg
    )


def independent_pass(
    orbit: OrbitElementSet,
    site: Site,
    window_us: tuple[int, int],
    fence: Fence,
    frame: Frame,
) -> tuple[int, int, int, float]:
    """(AOS, TCA, LOS, min off-boresight deg) of the single fence pass in the window."""

    def inside(t_us: int) -> bool:
        enu, range_m = independent_enu_range(orbit, site, t_us, frame)
        return _in_fence(enu, range_m, fence)

    def off(t_us: int) -> float:
        return _off_boresight_deg(independent_enu_range(orbit, site, t_us, frame)[0], fence)

    grid = list(range(window_us[0], window_us[1], US_PER_S))
    flags = [inside(t) for t in grid]
    first, last = flags.index(True), len(flags) - 1 - flags[::-1].index(True)
    tca = _tca(off, grid, first, last)
    return (
        _edge(inside, grid[first - 1], grid[first]),
        tca,
        _edge(inside, grid[last + 1], grid[last]),
        off(tca),
    )


def _edge(inside: object, outside_us: int, inside_us: int) -> int:
    """Whole-ms instant on the inside of the boundary, by plain interval halving."""
    assert callable(inside)
    low, high = outside_us // US_PER_MS, inside_us // US_PER_MS
    while abs(high - low) > 1:
        mid = (low + high) // 2
        if inside(mid * US_PER_MS):
            high = mid
        else:
            low = mid
    return high * US_PER_MS


def _tca(off: object, grid: list[int], first: int, last: int) -> int:
    assert callable(off)
    coarse = min(grid[first : last + 1], key=off)
    candidates = np.arange(
        coarse - TCA_SEARCH_S * US_PER_S, coarse + TCA_SEARCH_S * US_PER_S, US_PER_MS
    )
    return int(min(candidates, key=lambda t: off(int(t))))
