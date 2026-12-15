"""Clipped passes and edge ranges (P03 T0 + N5, N9; P02-R1-F04, Physics P-N1).

A run that touches the first / last scan sample has its AOS / LOS at the search-window edge, not
at a fence crossing: it is flagged, and never rejected as `SHORT_PASS` because its real length is
unknown. A pass with both edges real is still held to T_min. The edge ranges are checked against
PHY-13 / PHY-14 (GT_PHYSICS) through the real Skyfield chain.
"""

from __future__ import annotations

import numpy as np
import pytest
from tests.fixtures.orbits import orbit_of
from tests.fixtures.passes import SUTRA_RADAR, only_pass, search
from tests.fixtures.timetext import iso_to_us
from tests.unit.domain.orbit.test_pass_finder import (
    BASE_US,
    RADAR,
    WINDOW_END_US,
    pulse,
    samples_of,
    tilted,
    v_shaped,
)

from srs.domain.orbit.pass_finder import PassSearch, PassWindow, RejectionReason, find_passes
from srs.domain.orbit.ports import TimesUs, TopoSamples
from srs.domain.time.units import US_PER_MS, US_PER_SECOND

T_MIN_US = 20 * US_PER_SECOND
RANGE_TOL_KM = 0.05  # PHY-13 / PHY-14 range tolerance


def only_window(found: PassSearch) -> PassWindow:
    (window,) = [*found.passes, *(r.window for r in found.rejected)]
    return window


def flags(window: PassWindow) -> tuple[bool, bool]:
    return window.starts_in_view, window.ends_in_view


def test_a_whole_pass_has_both_edges_real() -> None:
    centre = BASE_US + 150 * US_PER_SECOND
    (window,) = find_passes(
        v_shaped(centre, 30 * US_PER_SECOND), RADAR, BASE_US, WINDOW_END_US
    ).passes
    assert flags(window) == (False, False)


def test_start_only_clip_is_flagged_and_accepted_even_when_short() -> None:
    """In view at the window start, 5 s left: AOS is the window start, the pass is kept."""
    end = BASE_US + 5 * US_PER_SECOND
    found = find_passes(pulse(BASE_US - 60 * US_PER_SECOND, end), RADAR, BASE_US, WINDOW_END_US)
    (window,) = found.passes
    assert flags(window) == (True, False)
    assert window.aos_us == BASE_US
    assert window.duration_us < T_MIN_US
    assert found.rejected == ()


def test_end_only_clip_is_flagged_and_accepted_even_when_short() -> None:
    """Rises 5 s before the window end and is still in view at it."""
    start = WINDOW_END_US - 5 * US_PER_SECOND
    found = find_passes(
        pulse(start, WINDOW_END_US + 60 * US_PER_SECOND), RADAR, BASE_US, WINDOW_END_US
    )
    (window,) = found.passes
    assert flags(window) == (False, True)
    assert window.los_us == WINDOW_END_US
    assert window.duration_us < T_MIN_US
    assert found.rejected == ()


def test_both_edges_clipped_when_the_target_is_in_view_the_whole_window() -> None:
    found = find_passes(
        pulse(BASE_US - 600 * US_PER_SECOND, WINDOW_END_US + 600 * US_PER_SECOND),
        RADAR,
        BASE_US,
        WINDOW_END_US,
    )
    (window,) = found.passes
    assert flags(window) == (True, True)
    assert (window.aos_us, window.los_us) == (BASE_US, WINDOW_END_US)


def test_a_pass_whose_aos_is_exactly_the_first_sample_is_a_clip() -> None:
    """Visible from the very first sample on (`first == 0`): AOS cannot be told from the edge."""
    found = find_passes(pulse(BASE_US, BASE_US + 30 * US_PER_SECOND), RADAR, BASE_US, WINDOW_END_US)
    (window,) = found.passes
    assert flags(window) == (True, False)
    assert window.aos_us == BASE_US


def test_an_unclipped_short_pass_is_still_rejected() -> None:
    start = BASE_US + 100 * US_PER_SECOND
    found = find_passes(pulse(start, start + 19 * US_PER_SECOND), RADAR, BASE_US, WINDOW_END_US)
    assert found.passes == ()
    assert [r.reason for r in found.rejected] == [RejectionReason.SHORT_PASS]
    assert flags(found.rejected[0].window) == (False, False)


def test_r1_probe_t5_window_starting_inside_the_pass() -> None:
    """P02-R1-F04 probe: T5 pass 07:33:05.996 - 07:34:27.939, window opens at 07:33:30."""
    start = iso_to_us("2026-11-03T07:33:30Z")
    found = search(orbit_of("T5"), "2026-11-03T07:33:30Z", "2026-11-03T07:50:00Z")
    (window,) = found.passes
    assert flags(window) == (True, False)
    assert window.aos_us == start
    assert window.los_us == pytest.approx(iso_to_us("2026-11-03T07:34:27.939Z"), abs=10_000)


def test_r1_probe_t5_window_ending_inside_the_pass() -> None:
    found = search(orbit_of("T5"), "2026-11-03T07:20:00Z", "2026-11-03T07:33:30Z")
    (window,) = found.passes
    assert flags(window) == (False, True)
    assert window.los_us == iso_to_us("2026-11-03T07:33:30Z")
    assert window.aos_us == pytest.approx(iso_to_us("2026-11-03T07:33:05.996Z"), abs=10_000)


def test_the_t5_pass_in_a_window_that_holds_it_has_no_flag() -> None:
    window = only_pass("T5", "2026-11-03T07:20:00Z", "2026-11-03T07:50:00Z")
    assert flags(window) == (False, False)


def km(range_m: float) -> float:
    return range_m / 1e3


def test_phy_13_edge_ranges() -> None:
    """PHY-13 IN range 1489.045 km, OUT range 900.481 km (+-0.05 km)."""
    (window,) = search(
        orbit_of("T4"), "2014-01-21T03:40:00Z", "2014-01-21T03:50:00Z", SUTRA_RADAR
    ).passes
    assert km(window.aos_range_m) == pytest.approx(1489.045, abs=RANGE_TOL_KM)
    assert km(window.los_range_m) == pytest.approx(900.481, abs=RANGE_TOL_KM)
    assert window.max_range_m == window.aos_range_m


def test_phy_14_edge_ranges() -> None:
    """PHY-14 IN range 440.929 km (top edge), OUT range 1484.449 km (+-0.05 km)."""
    (window,) = search(
        orbit_of("T4"), "2014-01-22T17:55:00Z", "2014-01-22T18:05:00Z", SUTRA_RADAR
    ).passes
    assert km(window.aos_range_m) == pytest.approx(440.929, abs=RANGE_TOL_KM)
    assert km(window.los_range_m) == pytest.approx(1484.449, abs=RANGE_TOL_KM)
    assert window.max_range_m == window.los_range_m


def test_synthetic_edge_ranges_come_from_the_samples_at_aos_and_los() -> None:
    """Range grows 1 km per second: the two edge ranges differ by the pass length."""
    centre, half = BASE_US + 150 * US_PER_SECOND, 30 * US_PER_SECOND

    def sample(times_us: TimesUs) -> TopoSamples:
        base = samples_of(lambda t: tilted(np.minimum(30.0 * np.abs(t - centre) / half, 90.0)))(
            times_us
        )
        range_m = 1.0e6 + (times_us - BASE_US) / US_PER_SECOND * 1_000.0
        return TopoSamples(base.t_us, base.enu, range_m, base.range_rate_mps)

    (window,) = find_passes(sample, RADAR, BASE_US, WINDOW_END_US).passes
    assert window.aos_range_m == pytest.approx(1.0e6 + (window.aos_us - BASE_US) / 1_000)
    assert window.los_range_m - window.aos_range_m == pytest.approx(window.duration_us / US_PER_MS)
    assert window.max_range_m == window.los_range_m
