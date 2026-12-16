"""A synthetic target for the compiler tests: straight-line az / el / range, no SGP4.

The compiler reaches a target only through the `Propagator` port (RULES A4), so a fake that
returns a prescribed direction, range and range rate at any instant is enough to test every
conversion. `LinearSky` moves at constant angular and range rates from `t0_us`; its `sample` obeys
the port contract (unit ENU vectors, range m, range rate m/s positive when the range grows).
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
from tests.fixtures.orbits import orbit_of

from srs.domain.orbit.elements import OrbitElementSet
from srs.domain.orbit.ports import TimesUs, TopoSamples
from srs.domain.orbit.site import Site

US = 1_000_000.0
SKY_SITE = Site(26.235936, 91.951668, 112.59)


@dataclass(frozen=True)
class LinearSky:
    """az / el in degrees and range in metres at `t0_us`, each changing at a constant rate."""

    t0_us: int
    az_deg: float
    el_deg: float
    range_m: float
    az_rate_dps: float = 0.0
    el_rate_dps: float = 0.0
    range_rate_mps: float = 0.0

    def sample(self, orbit: OrbitElementSet, site: Site, times_us: TimesUs) -> TopoSamples:
        seconds = (times_us - self.t0_us) / US
        az = np.radians(self.az_deg + self.az_rate_dps * seconds)
        el = np.radians(self.el_deg + self.el_rate_dps * seconds)
        enu = np.stack([np.cos(el) * np.sin(az), np.cos(el) * np.cos(az), np.sin(el)], axis=1)
        return TopoSamples(
            t_us=times_us,
            enu=enu,
            range_m=self.range_m + self.range_rate_mps * seconds,
            range_rate_mps=np.full(times_us.shape, self.range_rate_mps),
        )


def sky_orbit() -> OrbitElementSet:
    """Any valid element set: the fake ignores it, the cue evaluation reads its epoch."""
    return orbit_of("T4")


def true_angle_deg(az1: float, el1: float, az2: float, el2: float) -> float:
    """Angle between two (az, el) directions, atan2 form (accurate near zero)."""
    a1, e1, a2, e2 = map(math.radians, (az1, el1, az2, el2))
    one = np.array([math.cos(e1) * math.sin(a1), math.cos(e1) * math.cos(a1), math.sin(e1)])
    two = np.array([math.cos(e2) * math.sin(a2), math.cos(e2) * math.cos(a2), math.sin(e2)])
    return math.degrees(math.atan2(float(np.linalg.norm(np.cross(one, two))), float(one @ two)))
