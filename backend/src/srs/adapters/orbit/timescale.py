"""The pinned time data: leap seconds and UT1-UTC from Skyfield's bundled IERS tables (P02 T2).

Ported from DATS_Samay_Scheduler/backend/src/dats_samay/adapters/orbit/timescale.py (RULES R1.6),
without `valid_until_us` and the refresh-policy files (`iers_files.py`): nothing here depends on
the wall clock, so a date-dependent test cannot go stale.

Source: `skyfield/data/iers.npz`, shipped inside the `skyfield==1.55` wheel that `uv.lock` pins,
so nothing is downloaded at run time and the image build is reproducible. The file's sha256 is
pinned here and checked on every load, together with three known values (GT_PHYSICS "Pin the
time data"). Polar motion is not applied (Skyfield builtin has none): at most 0.0007 deg.
Adopting a fresher IERS table moves the goldens and needs a DEC plus the Physics reviewer.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from functools import cache
from pathlib import Path

import numpy as np
import skyfield
from numpy.typing import NDArray
from skyfield.api import load
from skyfield.timelib import Time, Timescale

from srs.domain.errors import DomainError
from srs.domain.time.units import US_PER_SECOND

PINNED_SKYFIELD_VERSION = "1.55"
PINNED_IERS_SHA256 = "c7d7536d898dfa9f8cd43e8044ff51e108cc8289675a13fee9822010a1c4935c"
IERS_FILE = "iers.npz"
S_PER_DAY = 86_400
US_PER_DAY = S_PER_DAY * US_PER_SECOND
UNIX_EPOCH_ISO_YEAR = 1970
LEAP_CHECK_TOLERANCE_S = 1e-6  # leap seconds are whole numbers; anything else is a bad table
DUT1_CHECK_TOLERANCE_S = 1e-3  # the pinned values below are quoted to 3 decimals


class TimeDataError(DomainError):
    """The bundled IERS data is not the pinned one, or no longer gives the pinned values."""


@dataclass(frozen=True, slots=True)
class PinnedPoint:
    """One known value: UT1-UTC and TAI-UTC at a UTC calendar instant."""

    utc: tuple[int, int, int, int, int]  # year, month, day, hour, minute
    dut1_s: float
    tai_utc_s: int
    source: str


# DUT1 for 2014 and 2026 are the golden pins (GT_PHYSICS "Pin the time data"). 2006 also agrees
# with IERS finals2000A.all (downloaded 2026-11-04) to 1e-6 s, as recorded by Samay.
PINNED_POINTS = (
    PinnedPoint((2006, 6, 28, 5, 6), 0.196, 33, "PHY-12 date; IERS finals2000A agrees"),
    PinnedPoint((2014, 1, 21, 5, 24), -0.117, 35, "PHY-11 / PHY-13 ISS pass; Skyfield 1.55"),
    PinnedPoint((2026, 11, 3, 7, 33), 0.088, 37, "PHY-10 / PHY-24 T5 pass; Skyfield 1.55"),
)


def iers_sha256() -> str:
    path = Path(skyfield.__file__).parent / "data" / IERS_FILE
    return hashlib.sha256(path.read_bytes()).hexdigest()


def dut1_and_leap_s(ts: Timescale, utc: tuple[int, int, int, int, int]) -> tuple[float, float]:
    """(UT1-UTC, TAI-UTC) in seconds at a UTC calendar instant, from `ts`."""
    t = ts.utc(*utc)
    # _leap_seconds() is private Skyfield API: acceptable only because Skyfield is pinned to
    # 1.55 (verify_time_data checks the version); re-check it when that pin moves.
    leap = float(t._leap_seconds())
    return float((t.ut1 - t.tai) * S_PER_DAY + leap), leap


def verify_time_data(ts: Timescale) -> None:
    """Raise TimeDataError unless the bundled data is exactly the pinned data."""
    if skyfield.__version__ != PINNED_SKYFIELD_VERSION:
        raise TimeDataError(f"skyfield {skyfield.__version__}, pinned {PINNED_SKYFIELD_VERSION}")
    if iers_sha256() != PINNED_IERS_SHA256:
        raise TimeDataError(f"{IERS_FILE} does not match the pinned sha256")
    for point in PINNED_POINTS:
        dut1, leap = dut1_and_leap_s(ts, point.utc)
        if abs(leap - point.tai_utc_s) > LEAP_CHECK_TOLERANCE_S:
            raise TimeDataError(f"TAI-UTC at {point.utc}: {leap} s, pinned {point.tai_utc_s} s")
        if abs(dut1 - point.dut1_s) > DUT1_CHECK_TOLERANCE_S:
            raise TimeDataError(
                f"time data at {point.utc}: UT1-UTC {dut1:+.4f} s, pinned {point.dut1_s}"
            )


@cache
def load_timescale() -> Timescale:
    """The verified builtin timescale. No file is read from disk beyond the wheel, no network."""
    ts = load.timescale(builtin=True)
    verify_time_data(ts)
    return ts


def to_skyfield_time(ts: Timescale, times_us: NDArray[np.int64]) -> Time:
    """Skyfield times for int64 UTC microseconds: whole days plus seconds of day, no big float."""
    days, rest_us = np.divmod(times_us, US_PER_DAY)
    return ts.utc(UNIX_EPOCH_ISO_YEAR, 1, 1 + days, 0, 0, rest_us / US_PER_SECOND)
