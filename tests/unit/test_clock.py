"""Clock port: system and fake implementations, exact microsecond conversion.

Ported from DATS_Samay_Scheduler/backend/tests/unit/test_clock.py (RULES R1.6).
"""

from __future__ import annotations

import pytest

from srs.core.clock import FakeClock, SystemClock, us_from_utc, utc_from_us

TEST_START_US = 1_793_786_400_750_000


def test_system_clock_reads_microseconds_utc_and_a_monotonic_counter() -> None:
    clock = SystemClock()
    first_ns, first_us = clock.monotonic_ns(), clock.now_us()
    assert clock.monotonic_ns() >= first_ns
    assert first_us > TEST_START_US  # later than 2026-11-04, i.e. really in microseconds


def test_fake_clock_only_moves_when_told() -> None:
    clock = FakeClock(TEST_START_US, monotonic_start_ns=5)
    assert (clock.now_us(), clock.monotonic_ns()) == (TEST_START_US, 5)
    clock.advance_us(250_000)
    assert clock.now_us() == TEST_START_US + 250_000
    assert clock.monotonic_ns() == 5 + 250_000_000


def test_fake_clock_refuses_to_run_backwards() -> None:
    with pytest.raises(ValueError, match="backwards"):
        FakeClock().advance_us(-1)


def test_utc_from_us_is_exact_and_aware() -> None:
    moment = utc_from_us(TEST_START_US)
    assert moment.isoformat() == "2026-11-04T10:00:00.750000+00:00"
    assert moment.utcoffset() is not None
    assert us_from_utc(moment) == TEST_START_US


def test_us_from_utc_refuses_a_naive_datetime() -> None:
    naive = utc_from_us(0).replace(tzinfo=None)
    with pytest.raises(ValueError, match="naive"):
        us_from_utc(naive)
