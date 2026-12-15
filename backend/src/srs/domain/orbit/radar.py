"""Radar geometry: echo delay, maximum unambiguous PRF, two-way Doppler and mid-dwell pointing.

New for P02 T3 (nothing to port: Samay's `domain/ephemeris/doppler.py` is one-way and its
pointing evaluates a pass at one instant, FND-002 / FND-009). Goldens: GT_PHYSICS PHY-20..22,
PHY-24, PHY-25.

Units. Ranges are metres, range rates m/s, carriers Hz, angles degrees. Sign convention (P01
PHASE-CHECK N2): `range_rate_mps` is positive when the range grows, so a closing target is
negative and `doppler_two_way_hz` is then **positive**.

Float against integer time (RULES R4.4). Echo delay is a float duration in microseconds, kept
exact for geometry (PHY-20 tolerance 1e-6 us). A frame, look or ICD field takes whole
microseconds, so the boundary calls `echo_delay_whole_us`, which **rounds up** (ceiling). That is
a single-delay convention with a rounding error below 1 us (one 1 MHz sample, under 150 m), not a
gate rule: an early-opening receive gate only costs noise samples, a late one clips the echo's
leading edge. For P04 / P05 the gate is `floor(2 * R_min / c)` .. `ceil(2 * R_max / c)` over the
range extent of the cue box (the conservative rounding on each side), not one rounded delay. The
ICD (P05) takes whole microseconds, not the float.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from srs.domain.errors import InvariantError
from srs.domain.orbit import visibility
from srs.domain.orbit.elements import OrbitElementSet
from srs.domain.orbit.ports import Propagator
from srs.domain.orbit.site import Site
from srs.domain.time.units import US_PER_SECOND

SPEED_OF_LIGHT_MPS = 299_792_458  # SI definition of the metre, exact (GT_PHYSICS "c")
ROUND_TRIP_FACTOR = 2  # the pulse travels out and back: delay 2R/c, Doppler 2 f v / c
HALF_DIVISOR = 2  # a dwell has a middle at half its length (floor for an odd number of us)


@dataclass(frozen=True, slots=True)
class Pointing:
    """Where the target is at one instant: direction, range and range rate at the site."""

    t_us: int
    azimuth_deg: float
    elevation_deg: float
    range_m: float
    range_rate_mps: float


def _require_positive_range(range_m: float) -> None:
    if not range_m > 0.0:
        raise InvariantError("range_m", "must be positive")


def echo_delay_us(range_m: float) -> float:
    """Round-trip echo delay 2R/c in microseconds, exact (a duration, not a timestamp)."""
    _require_positive_range(range_m)
    return ROUND_TRIP_FACTOR * range_m / SPEED_OF_LIGHT_MPS * US_PER_SECOND


def echo_delay_whole_us(range_m: float) -> int:
    """`echo_delay_us` rounded up to whole microseconds (one predicted delay, error < 1 us).

    Not a gate bound: a gate opens at floor(2 R_min / c) and closes at ceil(2 R_max / c).
    """
    return math.ceil(echo_delay_us(range_m))


def max_prf_hz(range_m: float) -> float:
    """Maximum unambiguous PRF c/2R: the echo of one pulse is back before the next is sent."""
    _require_positive_range(range_m)
    return SPEED_OF_LIGHT_MPS / (ROUND_TRIP_FACTOR * range_m)


def doppler_two_way_hz(carrier_hz: float, range_rate_mps: float) -> float:
    """Two-way (monostatic radar) Doppler shift f_D = -2 f rho_dot / c, in Hz.

    `range_rate_mps` is positive when the range grows, so a closing target (negative) gives a
    positive shift (FND-002; the one-way form, half of this, is the Samay formula and is wrong
    for a radar).
    """
    if not carrier_hz > 0.0:
        raise InvariantError("carrier_hz", "must be positive")
    return -ROUND_TRIP_FACTOR * carrier_hz * range_rate_mps / SPEED_OF_LIGHT_MPS


def mid_dwell_us(t_start_us: int, dwell_us: int) -> int:
    """The middle of a dwell, `t_start + dwell // 2` in whole microseconds (floor if odd)."""
    if dwell_us <= 0:
        raise InvariantError("dwell_us", "must be positive")
    return t_start_us + dwell_us // HALF_DIVISOR


def pointing_at_time(
    propagator: Propagator, orbit: OrbitElementSet, site: Site, t_us: int
) -> Pointing:
    """Azimuth, elevation, range and range rate of `orbit` at one instant (PHY-24 at AOS)."""
    samples = propagator.sample(orbit, site, np.array([t_us], dtype=np.int64))
    azimuth, elevation = visibility.azimuth_elevation_deg(samples.enu)
    return Pointing(
        t_us=t_us,
        azimuth_deg=float(azimuth[0]),
        elevation_deg=float(elevation[0]),
        range_m=float(samples.range_m[0]),
        range_rate_mps=float(samples.range_rate_mps[0]),
    )


def pointing_at(
    propagator: Propagator, orbit: OrbitElementSet, site: Site, t_start_us: int, dwell_us: int
) -> Pointing:
    """The direction the beam must point for a look: the target at **mid-dwell** (PHY-25).

    The beam is steered once per look and held, so the direction that centres the target for the
    whole dwell is the one at the middle. At the PHY-25 look the start-of-dwell direction is
    0.0531 deg off (angular rate 0.797 deg/s over half a 133.3 ms dwell).
    """
    return pointing_at_time(propagator, orbit, site, mid_dwell_us(t_start_us, dwell_us))
