"""The propagator port: the domain depends on this, never on sgp4 or Skyfield (RULES A4).

Ported from DATS_Samay_Scheduler/backend/src/dats_samay/domain/ephemeris/ports.py (RULES R1.6),
without `sun_enu` and `TleSource` (no sun flag and no live download here). This replaces the
earlier `state_teme(tle, t_us)` wording: the domain never needs TEME; the TEME state path is
`srs.adapters.orbit.sgp4_teme`, called directly by PHY-01..04.

Samples are columnar numpy arrays so a day at 1 s is one call. ENU is a unit vector at the
WGS-84 site, range is metres, range rate is m/s and is **positive when the range grows**
(a closing target is negative; `doppler_two_way_hz` states the same sign).
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol

import numpy as np
from numpy.typing import NDArray

from srs.domain.errors import InvariantError
from srs.domain.orbit.elements import OrbitElementSet
from srs.domain.orbit.site import Site

ENU_DIMENSIONS = 3

TimesUs = NDArray[np.int64]
FloatArray = NDArray[np.float64]


@dataclass(frozen=True, slots=True, eq=False)
class TopoSamples:
    """Topocentric samples of one satellite at `t_us` (int64 UTC microseconds, as given)."""

    t_us: TimesUs
    enu: FloatArray  # shape (n, 3), unit vectors (east, north, up)
    range_m: FloatArray
    range_rate_mps: FloatArray

    def __post_init__(self) -> None:
        count = self.t_us.shape[0]
        if self.enu.shape != (count, ENU_DIMENSIONS):
            raise InvariantError("enu", "must have shape (n, 3)")
        if self.range_m.shape != (count,):
            raise InvariantError("range_m", "must have shape (n,)")
        if self.range_rate_mps.shape != (count,):
            raise InvariantError("range_rate_mps", "must have shape (n,)")


class Propagator(Protocol):
    """TLE to topocentric samples. An SGP4 failure raises `OrbitError(code)`; never NaN rows."""

    def sample(self, orbit: OrbitElementSet, site: Site, times_us: TimesUs) -> TopoSamples: ...


# int64 UTC us -> topocentric samples of one target
SampleFn = Callable[[TimesUs], TopoSamples]


def propagator_sampler(propagator: Propagator, orbit: OrbitElementSet, site: Site) -> SampleFn:
    """Bind a propagator to one satellite and the site: the pass finder's input."""
    return lambda times_us: propagator.sample(orbit, site, times_us)
