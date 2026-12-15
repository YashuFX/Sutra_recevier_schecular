"""Pass finder on synthetic samples: edges on the millisecond, clipping, TCA, T_min, the fence.

Ported from DATS_Samay_Scheduler/backend/tests/unit/domain/test_pass_finder.py and
tests/golden/test_G-10_t_min_filter.py (RULES R1.6; G-ids are Samay's, so unit tests, no gate
mark). Samay's flag tests and the site-mask split are not ported (decision N1, P02 handoff); the
mask test becomes "an azimuth gap in the fence splits the pass". Samay's G-09 (`SiteMask`) is
dropped: the fence's own az / el limits replace it and no golden needs it.
"""

from __future__ import annotations

from collections.abc import Callable

import numpy as np
import pytest
from numpy.typing import NDArray

from srs.domain.errors import InvariantError
from srs.domain.orbit.pass_finder import (
    COARSE_STEP_US,
    PassSearch,
    PassWindow,
    RejectionReason,
    bisect_edge,
    find_passes,
    meets_t_min,
    minimum_in_bracket,
    runs_of_true,
)
from srs.domain.orbit.ports import SampleFn, TimesUs, TopoSamples
from srs.domain.orbit.site import Fence, RadarSite, Site
from srs.domain.time.units import US_PER_MS, US_PER_SECOND

BASE_US = 1_800_000_000_000_000
WINDOW_END_US = BASE_US + 300 * US_PER_SECOND
ZENITH_FENCE = Fence(0.0, 90.0, -180.0, 180.0, 60.0, 90.0, 0.0, None, 30.0)
RADAR = RadarSite(Site(13.0389, 77.5124, 920.0), ZENITH_FENCE)
SYNTHETIC_RANGE_M = 1.0e6
INSIDE_DEG, OUTSIDE_DEG = 10.0, 60.0  # off the zenith boresight
EDGE_DEG = 30.0  # the scan limit
SEED = 20261104
PHASE_COUNT = 10

DirectionFn = Callable[[TimesUs], NDArray[np.float64]]


def samples_of(direction: DirectionFn, range_m: float = SYNTHETIC_RANGE_M) -> SampleFn:
    """A synthetic sampler: the given unit ENU rows at a constant range."""

    def sample(times_us: TimesUs) -> TopoSamples:
        count = times_us.shape[0]
        return TopoSamples(
            np.asarray(times_us, dtype=np.int64),
            direction(times_us),
            np.full(count, range_m),
            np.zeros(count),
        )

    return sample


def tilted(theta_deg: NDArray[np.float64], azimuth_deg: float = 0.0) -> NDArray[np.float64]:
    theta, az = np.radians(theta_deg), np.radians(azimuth_deg)
    return np.stack([np.sin(theta) * np.sin(az), np.sin(theta) * np.cos(az), np.cos(theta)], axis=1)


def v_shaped(centre_us: int, half_us: int) -> SampleFn:
    """Off-zenith angle grows linearly with |t - centre| and is 30 deg at +-half."""

    def direction(times_us: TimesUs) -> NDArray[np.float64]:
        return tilted(np.minimum(EDGE_DEG * np.abs(times_us - centre_us) / half_us, 90.0))

    return samples_of(direction)


def run(sample: SampleFn, radar: RadarSite = RADAR) -> PassSearch:
    return find_passes(sample, radar, BASE_US, WINDOW_END_US)


def pulse(start_us: int, end_us: int) -> SampleFn:
    """10 deg off the boresight between `start` and `end` (closed, whole ms), 60 deg otherwise."""

    def direction(times_us: TimesUs) -> NDArray[np.float64]:
        inside = (times_us >= start_us) & (times_us <= end_us)
        return tilted(np.where(inside, INSIDE_DEG, OUTSIDE_DEG))

    return samples_of(direction)


def only_window(found: PassSearch) -> PassWindow:
    (window,) = [*found.passes, *(r.window for r in found.rejected)]
    return window


def test_symmetric_pass_has_tca_at_the_centre_and_edges_within_1_ms() -> None:
    centre = BASE_US + 150 * US_PER_SECOND + 123_456
    (window,) = run(v_shaped(centre, 30 * US_PER_SECOND)).passes
    assert abs(window.tca_us - centre) <= US_PER_MS
    assert abs(window.aos_us - (centre - 30 * US_PER_SECOND)) <= US_PER_MS
    assert abs(window.los_us - (centre + 30 * US_PER_SECOND)) <= US_PER_MS
    assert window.aos_us % US_PER_MS == 0
    assert window.los_us % US_PER_MS == 0
    assert window.aos_us < window.tca_us < window.los_us
    assert window.min_off_boresight_deg < 0.001


def test_a_pass_cut_by_the_window_start_is_clipped_to_it() -> None:
    (window,) = run(v_shaped(BASE_US + 10 * US_PER_SECOND, 30 * US_PER_SECOND)).passes
    assert window.aos_us == BASE_US


def test_a_pass_cut_by_the_window_end_is_clipped_to_the_window_end() -> None:
    (window,) = run(v_shaped(WINDOW_END_US - 5 * US_PER_SECOND, 30 * US_PER_SECOND)).passes
    assert WINDOW_END_US - 5 * US_PER_SECOND <= window.los_us <= WINDOW_END_US


def test_a_pass_rising_in_the_last_coarse_step_is_found() -> None:
    """AOS 2.5 s before the window end, default 5 s step (an old grid stopped at -5 s)."""
    window = only_window(run(v_shaped(WINDOW_END_US + 27_500_000, 30 * US_PER_SECOND)))
    assert abs(window.aos_us - (WINDOW_END_US - 2_500_000)) <= US_PER_MS
    assert window.los_us == WINDOW_END_US


def test_a_pass_rising_in_the_last_step_is_found_under_the_t_min_cap() -> None:
    """Same with T_min 2 s: the coarse step is capped at 2 s and AOS is 1 s before the end."""
    radar = RadarSite(RADAR.site, ZENITH_FENCE, t_min_s=2)
    found = run(v_shaped(WINDOW_END_US + 29 * US_PER_SECOND, 30 * US_PER_SECOND), radar)
    assert abs(only_window(found).aos_us - (WINDOW_END_US - US_PER_SECOND)) <= US_PER_MS


def test_a_pass_rising_exactly_at_the_window_end_is_not_listed() -> None:
    assert run(v_shaped(WINDOW_END_US + 30 * US_PER_SECOND, 30 * US_PER_SECOND)) == PassSearch(
        (), ()
    )


def test_nothing_in_view_gives_no_pass() -> None:
    assert run(v_shaped(BASE_US + 10_000 * US_PER_SECOND, 30 * US_PER_SECOND)) == PassSearch((), ())


def test_an_azimuth_gap_in_the_fence_splits_the_pass() -> None:
    """The fence replaces Samay's site mask: while the target is outside the azimuth limits
    the pass is cut in two, each long enough."""
    fence = Fence(0.0, 90.0, -45.0, 45.0, 0.0, 90.0, 0.0, None, 90.0)
    gap_start, gap_end = BASE_US + 100 * US_PER_SECOND, BASE_US + 150 * US_PER_SECOND

    def direction(times_us: TimesUs) -> NDArray[np.float64]:
        in_gap = (times_us > gap_start) & (times_us < gap_end)
        return np.where(
            in_gap[:, None],
            tilted(np.full(times_us.shape, 10.0), 100.0),
            tilted(np.full(times_us.shape, 10.0), 10.0),
        )

    found = run(samples_of(direction), RadarSite(RADAR.site, fence))
    assert len(found.passes) == 2


def test_a_window_that_ends_before_it_starts_is_refused() -> None:
    """P02-R1-F10: a typed error, not a silent empty result."""
    sample = v_shaped(BASE_US + 100 * US_PER_SECOND, 60 * US_PER_SECOND)
    with pytest.raises(InvariantError):
        find_passes(sample, RADAR, WINDOW_END_US, BASE_US)
    assert find_passes(sample, RADAR, BASE_US, BASE_US) == PassSearch((), ())


def test_the_range_limit_cuts_the_pass() -> None:
    """A satellite inside the angular box but beyond range_max is not in the fence."""
    fence = Fence(0.0, 90.0, -180.0, 180.0, 60.0, 90.0, 0.0, 500.0, 30.0)

    def direction(times_us: TimesUs) -> NDArray[np.float64]:
        return tilted(np.full(times_us.shape, 10.0))

    assert run(samples_of(direction, range_m=400_000.0), RadarSite(RADAR.site, fence)).passes != ()
    assert run(
        samples_of(direction, range_m=600_000.0), RadarSite(RADAR.site, fence)
    ) == PassSearch((), ())


def test_a_pass_visible_only_at_a_non_whole_ms_window_end_is_not_reported_at_all() -> None:
    """AOS at the closing whole-ms sample is not inside [start, end): no zero-length reject."""
    end_ms_us = BASE_US + 300 * US_PER_SECOND
    end_us = end_ms_us + 400  # the window ends 0.4 ms past a whole millisecond

    def rising(times_us: TimesUs) -> NDArray[np.float64]:
        return tilted(np.where(times_us >= end_ms_us, 0.0, OUTSIDE_DEG))

    found = find_passes(samples_of(rising), RADAR, BASE_US, end_us)
    assert found.passes == ()
    assert found.rejected == ()


def run_pulse(duration_us: int, offset_us: int = 0) -> PassSearch:
    start = BASE_US + 100 * US_PER_SECOND + offset_us
    return run(pulse(start, start + duration_us))


def test_19_s_is_rejected_short_pass() -> None:
    result = run_pulse(19 * US_PER_SECOND)
    assert result.passes == ()
    assert [r.reason for r in result.rejected] == [RejectionReason.SHORT_PASS]
    assert result.rejected[0].window.duration_us == 19 * US_PER_SECOND


def test_20_s_is_accepted_inclusive() -> None:
    result = run_pulse(20 * US_PER_SECOND)
    assert len(result.passes) == 1
    assert result.passes[0].duration_us == 20 * US_PER_SECOND


def test_a_20_s_pass_is_found_at_every_grid_phase() -> None:
    rng = np.random.default_rng(SEED)
    for offset_ms in rng.integers(0, COARSE_STEP_US // US_PER_MS, size=PHASE_COUNT):
        result = run_pulse(20 * US_PER_SECOND, int(offset_ms) * US_PER_MS)
        assert len(result.passes) == 1, offset_ms
        assert result.passes[0].duration_us == 20 * US_PER_SECOND


def test_meets_t_min_is_inclusive_in_exact_integers() -> None:
    assert meets_t_min(20 * US_PER_SECOND, 20)
    assert not meets_t_min(20 * US_PER_SECOND - 1, 20)


def test_bisect_edge_returns_the_inside_millisecond_for_both_directions() -> None:
    edge_us = 5_123_000
    assert bisect_edge(lambda t: t >= edge_us, 0, 10_000_000) == edge_us  # rising: AOS
    assert bisect_edge(lambda t: t <= edge_us, 10_000_000, 0) == edge_us  # falling: LOS


def test_minimum_in_bracket_finds_a_parabola_vertex_to_the_resolution() -> None:
    vertex_us = 7_654_321
    found = minimum_in_bracket(lambda t: ((t - vertex_us) / 1.0e6) ** 2, 0, 20_000_000)
    assert abs(found - vertex_us) <= 100


def test_runs_of_true_lists_first_and_last_index() -> None:
    flags = np.array([False, True, True, False, True, False, True])
    assert runs_of_true(flags) == [(1, 2), (4, 4), (6, 6)]
