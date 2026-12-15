"""The radar site and its pointing geometry: values from configuration, never constants.

Ported from DATS_Samay_Scheduler/backend/src/dats_samay/domain/model/station.py (RULES R1.6),
cut to what P02 needs: `Site`, the boresight, the cone half angle and the minimum pass length.
Samay's beam pool, carriers, grading and `SiteMask` are planner features and stay behind.
The test site (13.0389 N, 77.5124 E, 920 m, zenith boresight, 30 deg cone) is an ASSUMPTION
(Q-site) that lives in the tests and in settings, never here.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from srs.domain.errors import InvariantError

LAT_MAX_DEG = 90.0
LON_MAX_DEG = 180.0
CONE_MAX_DEG = 90.0
EnuVector = tuple[float, float, float]  # east, north, up
ZENITH_ENU: EnuVector = (0.0, 0.0, 1.0)  # Q-site: boresight Up until the array pointing is known
# ASSUMPTION (Q-site): a 30 deg half-angle cone around the boresight (ARCHITECTURE section 8).
DEFAULT_FOV_HALF_ANGLE_DEG = 30.0
DEFAULT_T_MIN_S = 20  # ASSUMPTION (as in Samay): shortest pass worth planning, whole seconds


@dataclass(frozen=True, slots=True)
class Site:
    """WGS-84 geodetic position of the radar."""

    lat_deg: float
    lon_deg: float
    height_m: float

    def __post_init__(self) -> None:
        if not -LAT_MAX_DEG <= self.lat_deg <= LAT_MAX_DEG:
            raise InvariantError("lat_deg", "must be -90..90")
        if not -LON_MAX_DEG <= self.lon_deg <= LON_MAX_DEG:
            raise InvariantError("lon_deg", "must be -180..180")


@dataclass(frozen=True, slots=True)
class RadarSite:
    """The site with its boresight, closed cone half angle and minimum pass length."""

    site: Site
    boresight_enu: EnuVector = ZENITH_ENU
    fov_half_angle_deg: float = DEFAULT_FOV_HALF_ANGLE_DEG
    t_min_s: int = DEFAULT_T_MIN_S

    def __post_init__(self) -> None:
        if not 0.0 < self.fov_half_angle_deg <= CONE_MAX_DEG:
            raise InvariantError("fov_half_angle_deg", "must be in (0, 90]")
        if self.t_min_s <= 0:
            raise InvariantError("t_min_s", "must be positive")
        if not math.hypot(*self.boresight_enu) > 0.0:
            raise InvariantError("boresight_enu", "must not be the zero vector")
