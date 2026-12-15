"""Tool B for the frame checks (P02 T2): sgp4 + GMST-82 + WGS-84 ENU and range.

Ported from DATS_Samay_Scheduler/tests/fixtures/independent_frames.py (RULES R1.6); the range
(`independent_enu_range`) is added for the fence box.

Test-only. It shares nothing with the adapter except the `sgp4` TEME state: the TEME -> ITRF
rotation is the IAU-82 GMST about the z axis (Vallado 2013, eq. 3-45), UT1 comes from a DUT1
that the caller passes (the pinned golden values, never Skyfield), and the local frame is
built from WGS-84 geodetic latitude. Samay's deliberate-bug switches (PHY-06..09 there) are not
ported: those ids are not ours.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray
from sgp4.api import Satrec

from srs.domain.orbit.elements import OrbitElementSet
from srs.domain.orbit.site import Site

WGS84_A_M = 6_378_137.0
WGS84_F = 1.0 / 298.257223563
WGS84_E2 = WGS84_F * (2.0 - WGS84_F)
UNIX_EPOCH_JD = 2_440_587.5
US_PER_DAY = 86_400_000_000
S_PER_DAY = 86_400.0
DUT1_2006_S = 0.196  # pinned, see timescale.PINNED_POINTS
DUT1_2014_S = -0.117
DUT1_2026_S = 0.088
M_PER_KM = 1000.0


def ecef_of_site(site: Site) -> NDArray[np.float64]:
    lat, lon = math.radians(site.lat_deg), math.radians(site.lon_deg)
    prime = WGS84_A_M / math.sqrt(1.0 - WGS84_E2 * math.sin(lat) ** 2)
    return np.array(
        [
            (prime + site.height_m) * math.cos(lat) * math.cos(lon),
            (prime + site.height_m) * math.cos(lat) * math.sin(lon),
            (prime * (1.0 - WGS84_E2) + site.height_m) * math.sin(lat),
        ]
    )


def gmst82_rad(jd_ut1: float) -> float:
    """Greenwich mean sidereal time, IAU-82 (Vallado 2013 eq. 3-47), radians."""
    centuries = (jd_ut1 - 2_451_545.0) / 36_525.0
    seconds = (
        67_310.54841
        + (876_600.0 * 3_600.0 + 8_640_184.812866) * centuries
        + 0.093104 * centuries**2
        - 6.2e-6 * centuries**3
    )
    return math.radians((seconds % S_PER_DAY) / 240.0)


def local_axes(site: Site) -> NDArray[np.float64]:
    """Rows east, north, up in ECEF, from the WGS-84 geodetic latitude and longitude."""
    lon, lat = math.radians(site.lon_deg), math.radians(site.lat_deg)
    return np.array(
        [
            [-math.sin(lon), math.cos(lon), 0.0],
            [-math.sin(lat) * math.cos(lon), -math.sin(lat) * math.sin(lon), math.cos(lat)],
            [math.cos(lat) * math.cos(lon), math.cos(lat) * math.sin(lon), math.sin(lat)],
        ]
    )


def _jd_parts(t_us: int) -> tuple[float, float]:
    days, rest_us = divmod(t_us, US_PER_DAY)
    return UNIX_EPOCH_JD + days, rest_us / US_PER_DAY


@dataclass(frozen=True)
class Frame:
    """DUT1 (UT1-UTC) of the date, a pinned golden value."""

    dut1_s: float = 0.0


def independent_enu_range(
    orbit: OrbitElementSet, site: Site, t_us: int, frame: Frame | None = None
) -> tuple[NDArray[np.float64], float]:
    """Unit ENU vector to the satellite (tool B) and the slant range in metres."""
    frame = frame if frame is not None else Frame()
    whole, fraction = _jd_parts(t_us)
    error, r_km, _ = Satrec.twoline2rv(orbit.line1, orbit.line2).sgp4(whole, fraction)
    if error:
        raise ValueError(f"sgp4 error {error}")
    theta = gmst82_rad(whole + fraction + frame.dut1_s / S_PER_DAY)
    cos_t, sin_t = math.cos(theta), math.sin(theta)
    rot = np.array([[cos_t, sin_t, 0.0], [-sin_t, cos_t, 0.0], [0.0, 0.0, 1.0]])
    r_ecef = rot @ (np.array(r_km) * M_PER_KM)
    enu = local_axes(site) @ (r_ecef - ecef_of_site(site))
    range_m = float(np.linalg.norm(enu))
    return np.asarray(enu / range_m, dtype=np.float64), range_m


def independent_enu(
    orbit: OrbitElementSet, site: Site, t_us: int, frame: Frame | None = None
) -> NDArray[np.float64]:
    """Unit ENU vector to the satellite (tool B)."""
    return independent_enu_range(orbit, site, t_us, frame)[0]


def angle_between_deg(a: NDArray[np.float64], b: NDArray[np.float64]) -> float:
    """Angle between two vectors in degrees (atan2 form)."""
    cross = float(np.linalg.norm(np.cross(a, b)))
    return math.degrees(math.atan2(cross, float(np.dot(a, b))))
