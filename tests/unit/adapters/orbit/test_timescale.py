"""Pinned time data (P02 T2): integrity, known values, microsecond-exact conversion.

Ported from DATS_Samay_Scheduler/backend/tests/unit/orbit/test_timescale.py (RULES R1.6), without
the `valid_until_us` tests (the table-end helper is not ported, see the P02 handoff).
"""

from __future__ import annotations

import numpy as np
import pytest
from tests.fixtures.timetext import iso_to_us

from srs.adapters.orbit import timescale
from srs.adapters.orbit.timescale import (
    PINNED_IERS_SHA256,
    PINNED_POINTS,
    TimeDataError,
    dut1_and_leap_s,
    iers_sha256,
    load_timescale,
    to_skyfield_time,
    verify_time_data,
)

SECONDS_PER_DAY = 86_400
MICROSECOND_S = 1e-6


def test_bundled_file_is_the_pinned_one() -> None:
    assert iers_sha256() == PINNED_IERS_SHA256


@pytest.mark.parametrize("point", PINNED_POINTS, ids=lambda p: str(p.utc[0]))
def test_pinned_dut1_and_leap_seconds(point: timescale.PinnedPoint) -> None:
    dut1, leap = dut1_and_leap_s(load_timescale(), point.utc)
    assert leap == point.tai_utc_s
    assert dut1 == pytest.approx(point.dut1_s, abs=1e-3)


def test_the_golden_dut1_values_are_the_pinned_ones() -> None:
    """GT_PHYSICS "Pin the time data": +0.088 s on 2026-11-03, -0.117 s on 2014-01-21."""
    dut1_by_year = {point.utc[0]: point.dut1_s for point in PINNED_POINTS}
    assert dut1_by_year[2026] == 0.088
    assert dut1_by_year[2014] == -0.117


def test_a_changed_file_or_version_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    ts = load_timescale()
    monkeypatch.setattr(timescale, "iers_sha256", lambda: "0" * 64)
    with pytest.raises(TimeDataError, match="sha256"):
        verify_time_data(ts)
    monkeypatch.undo()
    monkeypatch.setattr(timescale, "PINNED_SKYFIELD_VERSION", "0.0")
    with pytest.raises(TimeDataError, match="pinned"):
        verify_time_data(ts)


def test_wrong_leap_seconds_or_dut1_are_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    ts = load_timescale()
    monkeypatch.setattr(timescale, "dut1_and_leap_s", lambda _ts, _utc: (0.196, 37.0))
    with pytest.raises(TimeDataError, match="TAI-UTC"):
        verify_time_data(ts)
    monkeypatch.setattr(timescale, "dut1_and_leap_s", lambda _ts, _utc: (0.0, 33.0))
    with pytest.raises(TimeDataError, match="UT1-UTC"):
        verify_time_data(ts)


def test_conversion_keeps_microseconds_and_crosses_midnight() -> None:
    stamps = ["1970-01-01T00:00:00Z", "2014-01-21T05:23:55.402000Z", "2026-11-03T23:59:59.999999Z"]
    times = np.array([iso_to_us(s) for s in stamps], dtype=np.int64)
    ts = load_timescale()
    converted = to_skyfield_time(ts, times)
    assert converted.utc_strftime("%Y-%m-%dT%H:%M:%S")[0] == "1970-01-01T00:00:00"
    assert converted.utc_strftime("%Y-%m-%dT%H:%M:%S")[1] == "2014-01-21T05:23:55"
    # one microsecond later rolls the day: the two-part form must not lose it
    later = to_skyfield_time(ts, times[2:] + 1)
    assert later.utc_strftime("%Y-%m-%dT%H:%M:%S")[0] == "2026-11-04T00:00:00"
    days = (later.whole[0] - converted.whole[2]) + (
        later.tai_fraction[0] - converted.tai_fraction[2]
    )
    assert days * SECONDS_PER_DAY == pytest.approx(MICROSECOND_S, abs=2e-8)
