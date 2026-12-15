"""Pass finder: 5 s coarse scan, bisection to 1 ms, grid-refined TCA, T_min filter (P02 T2).

Ported from DATS_Samay_Scheduler/backend/src/dats_samay/domain/ephemeris/pass_finder.py
(RULES R1.6), moved from the zenith cone to the Sutra fence box (DEC-020) and from a direction
function to the `SampleFn` of the propagator port, because the box needs the range too.
Samay's pass flags and `NotPlannedReason` are not ported; the only reject reason kept is
`SHORT_PASS` (decision N1, recorded in the P02 handoff).

AOS is the first millisecond inside the fence, LOS the last millisecond inside it, TCA the minimum
off-boresight angle in between. Edges are bisected on a whole-millisecond lattice, so a synthetic
edge on a millisecond is returned exactly (a 20.000 s pass is accepted, inclusive T_min).
Samay zoomed in two vectorised stages (100 ms, then 1 ms) for its day-long budget; plain
interval halving is the same answer for a single crossing and is what GT PHY-13 states.

A pass shorter than the coarse step can slip between two samples; the step is therefore capped at
T_min, and anything shorter than T_min is dropped anyway. A pass that is already in view at the
start of the window, or still in view at its end, is clipped to the window and flagged
(`starts_in_view` / `ends_in_view`, P03 T0): its AOS / LOS is the window edge, not a fence crossing,
so its real length is unknown and it is never rejected as `SHORT_PASS`. The window end is
sampled too, so a pass whose AOS lies in the last coarse step is not missed (Samay R1-F04).
`aos_range_m` / `los_range_m` carry the range at the two edges (P03 N5): range is convex over one
pass, so the larger of the two is the pass's R_max, the input a dwell needs (DEC-023).

A window can hide an out-of-fence gap shorter than the coarse step (Physics F-04, D2: a 1.6 s
graze above el_max was merged in the P02 sweep). The window is where to look, not a promise that
every instant of it is inside: the look builder re-checks the fence at each look's mid-dwell with
`look_in_fence` (`look_check.py`) and defers a look outside it as `OUT_OF_FENCE`.

`tca_us` is the minimum **off-boresight** angle, not the closest approach (Physics F-05): a rule
that needs the nearest range (SNR, revisit) calls `min_range_us`, which can lie at an edge of the
window (PHY-14: the AOS edge, 440.929 km; PHY-13: the LOS edge, 900.481 km).
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from enum import Enum

import numpy as np
from numpy.typing import NDArray

from srs.domain.errors import InvariantError
from srs.domain.orbit.ports import FloatArray, SampleFn, TimesUs
from srs.domain.orbit.site import RadarSite
from srs.domain.orbit.visibility import in_fence, off_boresight_deg
from srs.domain.time.units import US_PER_MS, US_PER_SECOND

COARSE_STEP_US = 5 * US_PER_SECOND  # Samay DEC-023: 5 s coarse scan
TCA_RESOLUTION_US = 100  # the TCA search stops at 0.1 ms; the golden TCA tolerance is 50 ms
TCA_GRID_POINTS = 65  # per stage; 10 s -> 0.3 s -> 10 ms -> 0.3 ms -> 10 us
MIN_BRACKET_POINTS = 3  # fewer distinct grid points cannot be narrowed any further
InsideFn = Callable[[TimesUs], NDArray[np.bool_]]
OffsetFn = Callable[[TimesUs], FloatArray]


class RejectionReason(Enum):
    """Why a found pass is not a candidate (N1: the only reason is the length)."""

    SHORT_PASS = "SHORT_PASS"  # noqa: S105 -- a reason code, not a credential


@dataclass(frozen=True, slots=True)
class PassWindow:
    """One pass through the fence: AOS / TCA / LOS in int64 us on a whole millisecond.

    `starts_in_view` / `ends_in_view`: the run touches the first / last scan sample, so AOS / LOS
    is the search-window edge and not a real fence crossing (P02-R1-F04).
    """

    aos_us: int
    tca_us: int
    los_us: int
    min_off_boresight_deg: float
    aos_range_m: float
    los_range_m: float
    starts_in_view: bool
    ends_in_view: bool

    @property
    def duration_us(self) -> int:
        return self.los_us - self.aos_us

    @property
    def max_range_m(self) -> float:
        """R_max of the window: range is convex over one pass, so an edge holds the maximum."""
        return max(self.aos_range_m, self.los_range_m)


@dataclass(frozen=True, slots=True)
class RejectedPass:
    """A pass shorter than T_min: reported, never a candidate."""

    window: PassWindow
    reason: RejectionReason


@dataclass(frozen=True, slots=True)
class PassSearch:
    passes: tuple[PassWindow, ...]
    rejected: tuple[RejectedPass, ...]


def meets_t_min(duration_us: int, t_min_s: int) -> bool:
    """A pass is long enough when duration >= T_min, inclusive, in exact integers."""
    return duration_us >= t_min_s * US_PER_SECOND


def runs_of_true(visible: NDArray[np.bool_]) -> list[tuple[int, int]]:
    """(first, last) sample index of every run of True."""
    edges = np.diff(np.concatenate(([False], visible, [False])).astype(np.int8))
    first = np.flatnonzero(edges == 1)
    last = np.flatnonzero(edges == -1) - 1
    return list(zip(first.tolist(), last.tolist(), strict=True))


def bisect_edge(inside_at: Callable[[int], bool], outside_us: int, inside_us: int) -> int:
    """First whole-ms instant on the inside of the edge between an outside and an inside sample.

    Interval halving on the millisecond lattice: the invariant is outside(low) and inside(high),
    so it ends on adjacent milliseconds and returns the inside one (AOS for a rising edge, LOS
    for a falling one). One crossing per coarse step is assumed, as in Samay.
    """
    low_ms, high_ms = outside_us // US_PER_MS, inside_us // US_PER_MS
    while abs(high_ms - low_ms) > 1:
        mid_ms = (low_ms + high_ms) // 2
        if inside_at(mid_ms * US_PER_MS):
            high_ms = mid_ms
        else:
            low_ms = mid_ms
    return high_ms * US_PER_MS


def minimum_in_bracket(offset_many: OffsetFn, low_us: int, high_us: int) -> int:
    """Minimum of a unimodal function on [low, high] to `TCA_RESOLUTION_US`, in whole us.

    A coarse-to-fine grid (`TCA_GRID_POINTS` per stage): the same unimodal assumption as a
    golden-section search, in a handful of vectorised propagator calls instead of ~27.
    """
    low, high = low_us, high_us
    while True:
        grid = np.unique(np.linspace(low, high, TCA_GRID_POINTS).round().astype(np.int64))
        best = int(np.argmin(offset_many(grid)))
        if high - low <= TCA_RESOLUTION_US or grid.size < MIN_BRACKET_POINTS:
            return int(grid[best])
        low, high = int(grid[max(best - 1, 0)]), int(grid[min(best + 1, grid.size - 1)])


@dataclass(frozen=True, slots=True)
class _Scan:
    """The coarse grid with its fence flag and off-boresight angle."""

    grid_us: TimesUs
    visible: NDArray[np.bool_]
    off_deg: FloatArray


def _scan(sample: SampleFn, radar: RadarSite, start_us: int, end_us: int) -> _Scan:
    step_us = min(COARSE_STEP_US, radar.t_min_s * US_PER_SECOND)
    end_ms_us = end_us - end_us % US_PER_MS
    grid = np.arange(start_us - start_us % US_PER_MS, end_ms_us, step_us, dtype=np.int64)
    if grid.size == 0 or grid[-1] < end_ms_us:
        # The window end is a sample too, so a pass that rises in the last step is seen.
        grid = np.append(grid, np.int64(end_ms_us))
    samples = sample(grid)
    off = off_boresight_deg(samples.enu, radar.fence.boresight_enu)
    return _Scan(grid, in_fence(samples.enu, samples.range_m, radar.fence), off)


def _refine(sample: SampleFn, radar: RadarSite, scan: _Scan, run: tuple[int, int]) -> PassWindow:
    fence, boresight = radar.fence, radar.fence.boresight_enu

    def inside_at(t_us: int) -> bool:
        one = sample(np.array([t_us], dtype=np.int64))
        return bool(in_fence(one.enu, one.range_m, fence)[0])

    def offset(times_us: TimesUs) -> FloatArray:
        return off_boresight_deg(sample(times_us).enu, boresight)

    grid, (first, last) = scan.grid_us, run
    aos = int(grid[first])
    if first > 0:
        aos = bisect_edge(inside_at, int(grid[first - 1]), aos)
    los = int(grid[last])
    if last < grid.size - 1:
        los = bisect_edge(inside_at, int(grid[last + 1]), los)
    best = first + int(np.argmin(scan.off_deg[first : last + 1]))
    bracket_low = max(int(grid[max(best - 1, 0)]), aos)
    bracket_high = min(int(grid[min(best + 1, grid.size - 1)]), los)
    tca = minimum_in_bracket(offset, bracket_low, bracket_high)
    tca = min(max(tca, aos + US_PER_MS), los - US_PER_MS)
    min_off = float(offset(np.array([tca], dtype=np.int64))[0])
    edge_range_m = sample(np.array([aos, los], dtype=np.int64)).range_m
    return PassWindow(
        aos,
        tca,
        los,
        min_off,
        float(edge_range_m[0]),
        float(edge_range_m[1]),
        starts_in_view=first == 0,
        ends_in_view=last == grid.size - 1,
    )


def min_range_us(sample: SampleFn, window: PassWindow) -> int:
    """The instant of minimum range inside the window, to `TCA_RESOLUTION_US` (D4, N-C6).

    Range is convex over one pass, so the minimum is one point of a unimodal curve, found with
    the same search as the TCA; it is an edge of the window when the range only falls or only
    rises across the fence (PHY-14 AOS, PHY-13 LOS). Never read `PassWindow.tca_us` for this.
    """

    def range_at(times_us: TimesUs) -> FloatArray:
        return sample(times_us).range_m

    return minimum_in_bracket(range_at, window.aos_us, window.los_us)


def find_passes(sample: SampleFn, radar: RadarSite, start_us: int, end_us: int) -> PassSearch:
    """All passes with AOS in [start, end), refined to 1 ms; those under T_min are rejected."""
    if end_us < start_us:
        raise InvariantError("end_us", "the search window must not end before it starts")
    scan = _scan(sample, radar, start_us, end_us)
    accepted: list[PassWindow] = []
    rejected: list[RejectedPass] = []
    for run in runs_of_true(scan.visible):
        window = _refine(sample, radar, scan, run)
        if window.aos_us >= end_us - end_us % US_PER_MS:
            continue  # visible only at the closing sample: AOS is not inside [start, end)
        clipped = window.starts_in_view or window.ends_in_view  # real length unknown: keep it
        if clipped or meets_t_min(window.duration_us, radar.t_min_s):
            accepted.append(window)
        else:
            rejected.append(RejectedPass(window, RejectionReason.SHORT_PASS))
    return PassSearch(tuple(accepted), tuple(rejected))
