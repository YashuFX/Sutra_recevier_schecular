"""Visibility of a direction from the array: the Sutra fence box (DEC-020).

Ported from DATS_Samay_Scheduler/backend/src/dats_samay/domain/ephemeris/visibility.py
(`off_boresight_deg`, `azimuth_elevation_deg`, `in_cone`; RULES R1.6). The cone becomes the box
of `Fence`: azimuth relative to the boresight (wrap safe), elevation, range and the scan limit.
Samay's `SiteMask` is not ported (the fence's own limits replace it).

All functions take unit ENU vectors as a numpy array of shape (n, 3) and are vectorised, so a
day at 1 s is one call. Every limit is closed (<=), as the cone was (PHY-15); angles use the
atan2 form, which stays accurate near 0 and 180 degrees.
"""

from __future__ import annotations

import numpy as np
from numpy.typing import NDArray

from srs.domain.orbit.site import (
    AZ_FULL_TURN_DEG,
    AZ_HALF_TURN_DEG,
    M_PER_KM,
    EnuVector,
    Fence,
)

FloatArray = NDArray[np.float64]
BoolArray = NDArray[np.bool_]

# Rounding slack of a closed angular limit: a direction built exactly on an edge by cos/sin lands
# within 1e-12 deg of it; 1e-9 deg (~4 micro-arcsec) keeps "30.000 IN" without admitting "30.001".
EDGE_SLACK_DEG = 1e-9


def _unit(vector: EnuVector) -> FloatArray:
    axis = np.array(vector, dtype=np.float64)
    return axis / np.linalg.norm(axis)


def off_boresight_deg(enu: FloatArray, boresight: EnuVector) -> FloatArray:
    """Angle between each direction and the array boresight, degrees, 0..180."""
    axis = _unit(boresight)
    cross = np.linalg.norm(np.cross(enu, axis), axis=1)
    return np.degrees(np.arctan2(cross, enu @ axis))


def azimuth_elevation_deg(enu: FloatArray) -> tuple[FloatArray, FloatArray]:
    """Azimuth (clockwise from north, 0..360) and elevation (-90..90) in degrees."""
    azimuth = np.degrees(np.arctan2(enu[:, 0], enu[:, 1])) % AZ_FULL_TURN_DEG
    elevation = np.degrees(np.arcsin(np.clip(enu[:, 2], -1.0, 1.0)))
    return azimuth, elevation


def relative_azimuth_deg(azimuth_deg: FloatArray, boresight_az_deg: float) -> FloatArray:
    """Azimuth minus the boresight azimuth, wrapped into [-180, 180) (so 359 vs 1 is 2 apart)."""
    wrapped: FloatArray = (
        azimuth_deg - boresight_az_deg + AZ_HALF_TURN_DEG
    ) % AZ_FULL_TURN_DEG - AZ_HALF_TURN_DEG
    return wrapped


def _azimuth_inside(azimuth_deg: FloatArray, fence: Fence) -> BoolArray:
    """Relative azimuth in the closed [az_min, az_max]; -180 also counts as +180 (the wrap seam)."""
    relative = relative_azimuth_deg(azimuth_deg, fence.boresight_az_deg)
    slack = EDGE_SLACK_DEG
    direct = (relative >= fence.az_min_deg - slack) & (relative <= fence.az_max_deg + slack)
    seam = relative + AZ_FULL_TURN_DEG <= fence.az_max_deg + slack
    return direct | seam


def in_fence(enu: FloatArray, range_m: FloatArray, fence: Fence) -> BoolArray:
    """True where the direction is inside the closed fence box (DEC-020, GT PHY-13/14)."""
    azimuth, elevation = azimuth_elevation_deg(enu)
    slack = EDGE_SLACK_DEG
    inside = _azimuth_inside(azimuth, fence)
    inside &= (elevation >= fence.el_min_deg - slack) & (elevation <= fence.el_max_deg + slack)
    inside &= range_m >= fence.range_min_km * M_PER_KM
    if fence.range_max_km is not None:
        inside &= range_m <= fence.range_max_km * M_PER_KM
    scan = off_boresight_deg(enu, fence.boresight_enu)
    return inside & (scan <= fence.scan_limit_deg + slack)
