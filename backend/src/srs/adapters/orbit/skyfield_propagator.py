"""Skyfield implementation of the `Propagator` port: TEME -> GCRS -> ITRS -> ENU (P02 T2).

Ported from DATS_Samay_Scheduler/backend/src/dats_samay/adapters/orbit/skyfield_propagator.py
(RULES R1.6), without `sun_enu` (no sun flag here). This is the product propagator: the PHY-10..14
goldens were computed with Skyfield 1.55 and its builtin timescale (`timescale.py`).

Skyfield turns the SGP4 TEME state into GCRS with its own precession/nutation, subtracts the
WGS-84 site, and returns the topocentric vector in the site's East-North-Up frame (azimuth
clockwise from north, elevation from the geodetic horizon). Range rate is analytic, r.v/|r| from
the relative velocity, never a finite difference. An SGP4 error raises `OrbitError(code)` for the
first failing sample; no NaN row ever leaves this class.
"""

from __future__ import annotations

import hashlib
from collections import OrderedDict

import numpy as np
from skyfield.api import EarthSatellite, wgs84
from skyfield.timelib import Time, Timescale

from srs.adapters.orbit.sgp4_teme import code_of_message, satrec_of
from srs.adapters.orbit.timescale import load_timescale, to_skyfield_time
from srs.domain.orbit.elements import OrbitElementSet
from srs.domain.orbit.errors import OrbitError
from srs.domain.orbit.ports import FloatArray, TimesUs, TopoSamples
from srs.domain.orbit.site import M_PER_KM, Site

# Samay D1 budget: the nutation series (IAU 2000A) costs 0.5 s for a day at 5 s and depends only
# on the time grid, so many satellites on the same grid share one Skyfield `Time`.
TIME_CACHE_SIZE = 4
TIME_CACHE_MIN_POINTS = 1_000  # small refinement grids are cheap and would evict the day grid


def enu_from_alt_az(alt_rad: FloatArray, az_rad: FloatArray) -> FloatArray:
    """Unit vectors (n, 3) east, north, up from elevation and azimuth (clockwise from north)."""
    cos_el = np.cos(alt_rad)
    return np.stack([cos_el * np.sin(az_rad), cos_el * np.cos(az_rad), np.sin(alt_rad)], axis=1)


class SkyfieldPropagator:
    """`Propagator` over Skyfield + sgp4. Pass a timescale only in tests (mutation checks)."""

    def __init__(self, timescale: Timescale | None = None) -> None:
        self._ts = timescale if timescale is not None else load_timescale()
        self._times: OrderedDict[bytes, Time] = OrderedDict()

    def _skyfield_time(self, times_us: TimesUs) -> Time:
        """The Skyfield time for the grid, reused for an identical grid (pure: same input)."""
        grid = np.ascontiguousarray(times_us, dtype=np.int64)
        if grid.size < TIME_CACHE_MIN_POINTS:
            return to_skyfield_time(self._ts, grid)
        key = hashlib.sha256(grid.tobytes()).digest()
        cached = self._times.get(key)
        if cached is None:
            cached = to_skyfield_time(self._ts, grid)
            self._times[key] = cached
            if len(self._times) > TIME_CACHE_SIZE:
                self._times.popitem(last=False)
        else:
            self._times.move_to_end(key)
        return cached

    def sample(self, orbit: OrbitElementSet, site: Site, times_us: TimesUs) -> TopoSamples:
        satellite = EarthSatellite.from_satrec(satrec_of(orbit), self._ts)
        topos = wgs84.latlon(site.lat_deg, site.lon_deg, elevation_m=site.height_m)
        relative = (satellite - topos).at(self._skyfield_time(times_us))
        position = np.atleast_2d(relative.position.km.T)
        self._raise_on_failure(orbit, position, relative.message)
        alt, az, _ = relative.altaz()
        velocity = np.atleast_2d(relative.velocity.km_per_s.T)
        range_km = np.linalg.norm(position, axis=1)
        rate_kmps = np.einsum("ij,ij->i", position, velocity) / range_km
        return TopoSamples(
            t_us=np.asarray(times_us, dtype=np.int64),
            enu=enu_from_alt_az(np.atleast_1d(alt.radians), np.atleast_1d(az.radians)),
            range_m=range_km * M_PER_KM,
            range_rate_mps=rate_kmps * M_PER_KM,
        )

    @staticmethod
    def _raise_on_failure(orbit: OrbitElementSet, position: FloatArray, message: object) -> None:
        bad = np.flatnonzero(~np.isfinite(position).all(axis=1))
        if bad.size == 0:
            return
        messages = message if isinstance(message, list) else [message]
        first = messages[int(bad[0])]
        text = first if isinstance(first, str) else "non-finite state"
        code = code_of_message(first if isinstance(first, str) else None)
        raise OrbitError(code, text, norad_id=orbit.norad_id)
