"""The radar site and its fence box: values from configuration, never constants.

Ported from DATS_Samay_Scheduler/backend/src/dats_samay/domain/model/station.py (RULES R1.6),
cut to what P02 needs: `Site`, the boresight and the minimum pass length. Samay's zenith cone
(`scan_half_angle_deg`) is replaced by the Sutra fence box (DEC-020, ARCHITECTURE section 8):
azimuth relative to the boresight, elevation, range and an off-boresight scan limit. Samay's
beam pool, carriers, grading and `SiteMask` are planner features and stay behind (the fence's
own elevation and azimuth limits cover what a horizon mask did).

No site or fence value is a literal here: the Sutra defaults live in `srs.core.settings`, and the
Samay test site (13.0389 N, 77.5124 E, 920 m, box el 60..90 about zenith) lives in the tests.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from srs.domain.errors import InvariantError

LAT_MAX_DEG = 90.0
LON_MAX_DEG = 180.0
AZ_HALF_TURN_DEG = 180.0  # relative azimuth is -180..180 about the boresight azimuth
AZ_FULL_TURN_DEG = 360.0
EL_MAX_DEG = 90.0
SCAN_LIMIT_MAX_DEG = 180.0  # an off-boresight angle never exceeds a half turn
M_PER_KM = 1000.0
DEFAULT_T_MIN_S = 20  # ASSUMPTION (as in Samay): shortest pass worth planning, whole seconds
EnuVector = tuple[float, float, float]  # east, north, up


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


def _check_span(name: str, low: float, high: float, limit: float) -> None:
    """Both ends inside +-limit and low <= high; the error names the end that is wrong."""
    if not -limit <= low <= limit:
        raise InvariantError(f"{name}_min_deg", f"must be within +-{limit:g}")
    if not -limit <= high <= limit:
        raise InvariantError(f"{name}_max_deg", f"must be within +-{limit:g}")
    if low > high:
        raise InvariantError(f"{name}_max_deg", f"must not be below {name}_min_deg")


@dataclass(frozen=True, slots=True)
class Fence:
    """The Sutra fence box (DEC-020): where the array may look, a closed region.

    A direction is inside when all four hold: its azimuth relative to `boresight_az_deg` is in
    [az_min, az_max]; its elevation is in [el_min, el_max]; its range is in [range_min, range_max]
    (`range_max_km` None means no upper limit); and its angle off the boresight is at most
    `scan_limit_deg`. Azimuth is clockwise from north; relative azimuth is wrapped to -180..180,
    so a fence across north works. `boresight_az_deg` / `boresight_el_deg` give the array axis.
    """

    boresight_az_deg: float
    boresight_el_deg: float
    az_min_deg: float
    az_max_deg: float
    el_min_deg: float
    el_max_deg: float
    range_min_km: float
    range_max_km: float | None
    scan_limit_deg: float

    def __post_init__(self) -> None:
        if not -EL_MAX_DEG <= self.boresight_el_deg <= EL_MAX_DEG:
            raise InvariantError("boresight_el_deg", "must be -90..90")
        _check_span("az", self.az_min_deg, self.az_max_deg, AZ_HALF_TURN_DEG)
        _check_span("el", self.el_min_deg, self.el_max_deg, EL_MAX_DEG)
        if self.range_min_km < 0.0:
            raise InvariantError("range_min_km", "must not be negative")
        if self.range_max_km is not None and self.range_max_km <= self.range_min_km:
            raise InvariantError("range_max_km", "must exceed range_min_km")
        if not 0.0 < self.scan_limit_deg <= SCAN_LIMIT_MAX_DEG:
            raise InvariantError("scan_limit_deg", "must be in (0, 180]")

    @property
    def boresight_enu(self) -> EnuVector:
        """The array axis as a unit vector (east, north, up)."""
        az, el = math.radians(self.boresight_az_deg), math.radians(self.boresight_el_deg)
        return (math.cos(el) * math.sin(az), math.cos(el) * math.cos(az), math.sin(el))


@dataclass(frozen=True, slots=True)
class RadarSite:
    """The site with its fence box and minimum pass length."""

    site: Site
    fence: Fence
    t_min_s: int = DEFAULT_T_MIN_S

    def __post_init__(self) -> None:
        if self.t_min_s <= 0:
            raise InvariantError("t_min_s", "must be positive")
