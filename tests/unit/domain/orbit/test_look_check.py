"""The look builder's checks: the fence at mid-dwell and the class window (P04 D2, N-C2, N-B2).

The Physics synthetic case (P02 F-04) is the test of D2: the pass window 15:10:52.915 to
15:14:10.622 spans a 1.6 s graze above el_max, and a look whose mid-dwell is in the graze is
`OUT_OF_FENCE` while a look elsewhere in the same window is built.
"""

from __future__ import annotations

import numpy as np
import pytest
from tests.fixtures.graze import (
    AOS_US,
    GRAZE_END_US,
    GRAZE_START_US,
    LOS_US,
    SEARCH_END,
    SEARCH_START,
    graze_orbit,
    graze_sampler,
)
from tests.fixtures.orbits import orbit_of
from tests.fixtures.passes import SUTRA_RADAR, SUTRA_SITE, sampler_for, search
from tests.fixtures.waveforms import DEFAULT_TABLE

from srs.domain.orbit import visibility
from srs.domain.orbit.look_check import (
    LookRefusal,
    look_in_class_window,
    look_in_fence,
    refuse_look,
)
from srs.domain.orbit.radar import mid_dwell_us
from srs.domain.orbit.waveform import dwell_us, look_waveform

DWELL_US = 33_360  # 10 pulses x PRI 3336 (the 500 km class): about 30 ms at 425 km (Physics P3)
GRAZE_MID_US = (GRAZE_START_US + GRAZE_END_US) // 2
ELEVATION_OVER_EDGE_DEG = 70.015
KM = 1000.0


def _start_for_mid(mid_us: int, dwell: int = DWELL_US) -> int:
    return mid_us - dwell // 2


def test_the_synthetic_pass_window_spans_a_graze_above_el_max() -> None:
    (window,) = search(graze_orbit(), SEARCH_START, SEARCH_END, SUTRA_RADAR).passes
    assert (window.aos_us, window.los_us) == (AOS_US, LOS_US)  # one window, 15:10:52.915 ...
    times = np.arange(window.aos_us, window.los_us, 10_000, dtype=np.int64)
    samples = graze_sampler()(times)
    inside = visibility.in_fence(samples.enu, samples.range_m, SUTRA_RADAR.fence)
    outside = times[~inside]
    assert (int(outside.min()), int(outside.max())) == (GRAZE_START_US, GRAZE_END_US)
    assert 1.5e6 <= outside.max() - outside.min() <= 1.7e6  # Physics: 1.60 s
    _, elevation = visibility.azimuth_elevation_deg(samples.enu[~inside])
    assert float(elevation.max()) == pytest.approx(ELEVATION_OVER_EDGE_DEG, abs=1e-3)


def test_a_look_whose_mid_dwell_is_in_the_graze_is_out_of_fence() -> None:
    sample = graze_sampler()
    start_us = _start_for_mid(GRAZE_MID_US)
    assert mid_dwell_us(start_us, DWELL_US) == GRAZE_MID_US
    assert not look_in_fence(sample, SUTRA_RADAR, start_us, DWELL_US)
    waveform_id, dwell = look_waveform(430 * KM, 430 * KM, 10, DEFAULT_TABLE)
    refusal = refuse_look(sample, SUTRA_RADAR, start_us, dwell, waveform_id, DEFAULT_TABLE)
    assert refusal is LookRefusal.OUT_OF_FENCE


@pytest.mark.parametrize("seconds_from_aos", [0.001, 3.0, 8.0, 60.0, 150.0, 197.0])
def test_a_look_elsewhere_in_the_same_window_is_in_the_fence(seconds_from_aos: float) -> None:
    start_us = AOS_US + round(seconds_from_aos * 1e6)
    assert look_in_fence(graze_sampler(), SUTRA_RADAR, start_us, DWELL_US)


def test_the_check_uses_the_mid_dwell_not_the_start() -> None:
    """A dwell that starts inside but is centred in the graze is refused; the reverse is built."""
    sample = graze_sampler()
    step_us = 10_000  # the grid of the graze test: both ends below are on-grid instants
    starts_in = GRAZE_START_US - step_us
    assert look_in_fence(sample, SUTRA_RADAR, starts_in, 1_000)  # all of it inside
    assert not look_in_fence(sample, SUTRA_RADAR, starts_in, 4 * step_us)  # mid = graze + 10 ms
    starts_out = GRAZE_END_US - step_us
    assert not look_in_fence(sample, SUTRA_RADAR, starts_out, 1_000)  # all of it outside
    assert look_in_fence(sample, SUTRA_RADAR, starts_out, 4 * step_us)  # mid = graze end + 10 ms


def test_the_class_window_must_hold_the_range_at_the_end_plus_the_gate() -> None:
    """N-B2: a 1489.045 km entry with a 20 km gate does not fit a 1500 km class; the 1750 does."""
    (sutra,) = search(
        orbit_of("T4"), "2014-01-21T03:40:00Z", "2014-01-21T03:50:00Z", SUTRA_RADAR
    ).passes
    sample = sampler_for(orbit_of("T4"), SUTRA_SITE)
    dwell = dwell_us(6, 10, DEFAULT_TABLE)  # class 6 = 1500 km
    assert not look_in_class_window(sample, sutra.aos_us, dwell, 6, DEFAULT_TABLE)  # 1489 + 20
    assert look_in_class_window(sample, sutra.aos_us, dwell, 7, DEFAULT_TABLE)  # 1750 km class
    # R(t_end) counts, not only R(t_start): late in the pass the range is 900 km, so class 4 fits
    late = sutra.los_us - 200_000
    assert look_in_class_window(sample, late, 100_000, 4, DEFAULT_TABLE)  # 900 + 20 <= 1000


def test_a_look_that_runs_into_a_longer_range_is_refused_by_its_end() -> None:
    """PHY-14 range grows. Class 4 (1000 km) holds the start (<= 980 km + gate) but not the end."""
    (window,) = search(
        orbit_of("T4"), "2014-01-22T17:55:00Z", "2014-01-22T18:05:00Z", SUTRA_RADAR
    ).passes
    sample = sampler_for(orbit_of("T4"), SUTRA_SITE)
    grid = np.arange(window.aos_us, window.los_us, 100_000, dtype=np.int64)
    limit_m = 1000 * KM - DEFAULT_TABLE.gate_half_length_m  # R + gate <= class window
    crossing_us = int(grid[int(np.argmax(sample(grid).range_m > limit_m))])
    start_us, dwell = crossing_us - 300_000, 600_000  # centred on the 100 ms grid crossing
    assert look_in_class_window(sample, start_us, 1_000, 4, DEFAULT_TABLE)  # the start alone fits
    assert not look_in_class_window(sample, start_us, dwell, 4, DEFAULT_TABLE)  # its end does not
    refusal = refuse_look(sample, SUTRA_RADAR, start_us, dwell, 4, DEFAULT_TABLE)
    assert refusal is LookRefusal.CLASS_WINDOW
    assert refuse_look(sample, SUTRA_RADAR, start_us, dwell, 5, DEFAULT_TABLE) is None  # 1250 km
