"""The real-sky pass search on 28057 (T3): the zenith pass and the scan limit swept.

Ported from DATS_Samay_Scheduler/tests/golden/test_G-06_pass_aos_tca_los.py and
test_G-07_cone_sweep.py (RULES R1.6; the G-ids are Samay's, so these are unit tests without a
gate mark). The cone half angle is the fence's scan limit (box az -180..180, el 60..90);
values are Samay's GT_CORE goldens.
Regression tolerance 5 ms; the independent-tool comparison is test_pass_crosscheck.py.
"""

from __future__ import annotations

from functools import cache

import pytest
from tests.fixtures.orbits import orbit_of
from tests.fixtures.passes import NEAR_ZENITH_DEG, US_PER_DAY, search_us, zenith_radar
from tests.fixtures.timetext import iso_to_us

from srs.domain.orbit.pass_finder import PassSearch, PassWindow, RejectionReason

TOL_US = 5_000
SEARCH_DAYS = 3
EDGE_PASS_TCA = iso_to_us("2006-06-27T16:40:45.941Z")
EDGE_DURATION_US = 51_618_000
SHORT_DURATION_US = 14_316_000
T_MIN_ALLOWING_S = 10


@cache
def search_t3(scan_deg: float, t_min_s: int = 20) -> PassSearch:
    orbit = orbit_of("T3")
    radar = zenith_radar(scan_deg, t_min_s)
    return search_us(orbit, orbit.epoch_us, orbit.epoch_us + SEARCH_DAYS * US_PER_DAY, radar)


def edge_pass(found: PassSearch) -> PassWindow | None:
    """The 16:40:45.941 pass, among the candidates or the SHORT_PASS rejects."""
    windows = (*found.passes, *(r.window for r in found.rejected))
    return next((w for w in windows if abs(w.tca_us - EDGE_PASS_TCA) < 1_000_000), None)


def test_first_near_zenith_pass_matches_the_golden() -> None:
    first = next(w for w in search_t3(30.0).passes if w.min_off_boresight_deg < NEAR_ZENITH_DEG)
    assert abs(first.aos_us - iso_to_us("2006-06-28T05:05:05.675Z")) <= TOL_US
    assert abs(first.tca_us - iso_to_us("2006-06-28T05:06:02.208Z")) <= TOL_US
    assert abs(first.los_us - iso_to_us("2006-06-28T05:06:58.736Z")) <= TOL_US
    assert abs(first.duration_us - 113_062_000) <= TOL_US
    assert first.min_off_boresight_deg == pytest.approx(7.643, abs=0.001)


def test_the_edge_pass_matches_the_golden() -> None:
    found = edge_pass(search_t3(30.0))
    assert found is not None
    assert abs(found.aos_us - iso_to_us("2006-06-27T16:40:20.132Z")) <= TOL_US
    assert abs(found.tca_us - EDGE_PASS_TCA) <= TOL_US
    assert abs(found.los_us - iso_to_us("2006-06-27T16:41:11.749Z")) <= TOL_US
    assert abs(found.duration_us - EDGE_DURATION_US) <= TOL_US
    assert found.min_off_boresight_deg == pytest.approx(27.275, abs=0.001)


def test_exactly_two_cone_passes_in_three_days() -> None:
    found = search_t3(30.0)
    assert len(found.passes) == 2
    assert found.rejected == ()


def test_scan_27_loses_the_pass() -> None:
    found = search_t3(27.0)
    assert edge_pass(found) is None
    assert len(found.passes) == 1


def test_scan_27_5_finds_a_14_second_pass_that_is_too_short() -> None:
    """GT_CORE G-07: 14.316 s (16:40:38.784 to 16:40:53.099), SHORT_PASS at T_min 20 s."""
    found = search_t3(27.5)
    assert len(found.passes) == 1  # the zenith pass; the edge pass is not a candidate
    (short,) = found.rejected
    assert short.reason is RejectionReason.SHORT_PASS
    window = short.window
    assert abs(window.tca_us - EDGE_PASS_TCA) < 1_000_000
    assert abs(window.aos_us - iso_to_us("2006-06-27T16:40:38.784Z")) <= TOL_US
    assert abs(window.los_us - iso_to_us("2006-06-27T16:40:53.099Z")) <= TOL_US
    assert abs(window.duration_us - SHORT_DURATION_US) <= TOL_US
    assert window.min_off_boresight_deg == pytest.approx(27.275, abs=0.001)


def test_scan_27_5_pass_is_a_candidate_when_t_min_allows() -> None:
    found = search_t3(27.5, t_min_s=T_MIN_ALLOWING_S)
    assert found.rejected == ()
    assert edge_pass(found) is not None
