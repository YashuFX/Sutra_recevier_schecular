"""SGP4 in TEME through the `sgp4` library, with its error codes surfaced (GT PHY-01..04).

Ported from DATS_Samay_Scheduler/backend/src/dats_samay/adapters/orbit/sgp4_teme.py (RULES R1.6).
The only module of the SGP4 state path; it may import sgp4 (RULES A4). Every non-zero library
code becomes `OrbitError(code)`: it is never swallowed and never returned as a NaN row.
"""

from __future__ import annotations

from dataclasses import dataclass

from sgp4.api import SGP4_ERRORS, Satrec

from srs.domain.orbit.elements import NORAD_FIELD, OrbitElementSet, decode_norad
from srs.domain.orbit.errors import OrbitError

ERROR_CODE_BY_MESSAGE = {message: code for code, message in SGP4_ERRORS.items()}
UNKNOWN_ERROR_CODE = -1  # a NaN state whose message sgp4 did not name
SGP4_OK = 0


@dataclass(frozen=True, slots=True)
class TemeState:
    """Position and velocity in the TEME frame of date: km and km/s."""

    r_km: tuple[float, float, float]
    v_kmps: tuple[float, float, float]


def satrec_of(orbit: OrbitElementSet) -> Satrec:
    """The sgp4 record for a validated element set (WGS-72, sgp4's default and Vallado's)."""
    return Satrec.twoline2rv(orbit.line1, orbit.line2)


def code_of_message(message: str | None) -> int:
    """sgp4 error code for the message Skyfield attaches to a NaN position."""
    return UNKNOWN_ERROR_CODE if message is None else ERROR_CODE_BY_MESSAGE.get(message, -1)


def propagate_lines(line1: str, line2: str, tsince_min: float) -> TemeState:
    """TEME state `tsince_min` minutes after the epoch of raw lines.

    Raw lines, not an element set: the Vallado cases 33333-33335 carry no valid checksum.
    """
    code, r, v = Satrec.twoline2rv(line1, line2).sgp4_tsince(tsince_min)
    if code != SGP4_OK:
        raise OrbitError(
            code, SGP4_ERRORS.get(code, "unknown"), norad_id=decode_norad(line1[NORAD_FIELD])
        )
    return TemeState((r[0], r[1], r[2]), (v[0], v[1], v[2]))


def propagate_tsince(orbit: OrbitElementSet, tsince_min: float) -> TemeState:
    """TEME state `tsince_min` minutes after the TLE epoch; OrbitError(code) if SGP4 refuses."""
    return propagate_lines(orbit.line1, orbit.line2, tsince_min)
