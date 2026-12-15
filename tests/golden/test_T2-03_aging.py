"""T2-03: aging. Golden source: GT_CORE.md (T2-03), DEC-027.

"One search look deferred `NO_ROOM` in 3 frames running: in frame 4 it is ranked as `cued`; a
property test: at offered load <= 0.8 no demand waits more than `age_promote` x 3 frames."

The property is stated for looks that can be placed whole. DEC-027 / P3-N8 restrict the generator
to dwell <= C = (1 - s) F; the Developer found that this is NOT enough (P04 S2, FINDING for the
Reviewer and the Physics reviewer): a search look of 79 835 us behind a confirm look of 19 966 us
ends 1 us past F - g, and confirm is never promoted, so a steady confirm stream (load about 0.2)
keeps it `NO_ROOM` for as long as the stream lasts. That is fragmentation, not load, and the wait
is bounded only by the stream (`test_t2_03_known_limit_...` pins it). The generator is therefore
restricted further to dwell <= MAX_DWELL_US = 40 000 us (ASSUMPTION; 49 950 = (F - g) / 2 also
holds but touches the bound, 9 frames). A 133 430 us look can launch only when the carry-in is
at most 26 570 us (DEC-026 rule 7); long looks have their own launch-aware property below (a
stream of 2000 km looks, one per two frames at most, waits at most one frame).

Load is sum(dwell + g) / F over the demands that arrive in any `age_promote` consecutive frames,
search included.
"""

from __future__ import annotations

import pytest
from hypothesis import HealthCheck, given
from hypothesis import settings as hyp_settings
from hypothesis import strategies as st
from tests.golden.tier2_fixture import GT_T2_CONFIG
from tests.golden.tier2_sim import run_frames

from srs.domain.tier2.model import DeferReason, LookClass, LookDemand, promoted_class
from srs.domain.tier2.pack import pack_frame
from srs.domain.tier2.sequence import next_ages

pytestmark = pytest.mark.gate("T2-03")

CFG = GT_T2_CONFIG
F, G, C = CFG.frame_us, CFG.switch_guard_us, CFG.non_search_cap_us
WINDOW = CFG.age_promote  # the load window, in frames (DEC-027)
MAX_WAIT_FRAMES = CFG.age_promote * 3  # GT_CORE T2-03
MAX_LOAD = 0.8  # GT_CORE T2-03 (and 1 - the search share)
LONG_US = 133_430  # 10 x PRI 13 343, the 2000 km class (DEC-023)
MAX_DWELL_US = 40_000  # ASSUMPTION: generator limit under which the property holds (see above)
DRAIN_FRAMES = 4 * MAX_WAIT_FRAMES


def _track(look_id: int, dwell_us: int, deadline: int | None = 1) -> LookDemand:
    return LookDemand(look_id, look_id, LookClass.TRACK, dwell_us, deadline, 1)


def _search(look_id: int, age: int = 0) -> LookDemand:
    return LookDemand(look_id, look_id, LookClass.SEARCH, 20_000, None, 1, age)


def test_t2_03_a_search_look_deferred_no_room_three_frames_running_ranks_cued_in_frame_4() -> None:
    """Four 20 000 us tracks fill 0..80 300 us; the search look would end at 100 400 > 99 900."""
    queue: tuple[LookDemand, ...] = (_search(9),)
    for frame_k in range(3):
        offered = (*(_track(n + 10 * frame_k, 20_000) for n in range(1, 5)), *queue)
        pack = pack_frame(frame_k, offered, 0, CFG)
        assert [(d.look_id, d.reason) for d in pack.deferred] == [(9, DeferReason.NO_ROOM)]
        assert promoted_class(queue[0].cls, queue[0].age, CFG.age_promote) is LookClass.SEARCH
        queue = next_ages(pack, offered)
    assert queue[0].age == 3
    assert promoted_class(queue[0].cls, queue[0].age, CFG.age_promote) is LookClass.CUED  # frame 4
    assert queue[0].cls is LookClass.SEARCH  # only the sort rank changed (DEC-027)

    # Frame 4 shows the rank: three tracks leave room for ONE 20 000 us search look. The fresh
    # search look S2 has the lower id and would win the room; the aged one (rank cued) goes first.
    fresh = _search(2)
    frame_4 = pack_frame(3, (*(_track(n, 20_000) for n in (20, 21, 22)), fresh, queue[0]), 0, CFG)
    assert [p.look_id for p in frame_4.placed] == [20, 21, 22, 9]
    assert [(d.look_id, d.reason) for d in frame_4.deferred] == [(2, DeferReason.NO_ROOM)]
    assert frame_4.placed[-1].cls is LookClass.SEARCH  # the placed look is still search


def _arrivals(draw_frames: list[list[tuple[int, int, int]]]) -> list[list[LookDemand]]:
    """Turn drawn (class, dwell, deadline offset) triples into demands with unique ids, then drop
    looks from the end of each frame until every `WINDOW`-frame window is at most `MAX_LOAD`."""
    classes = (LookClass.CONFIRM, LookClass.TRACK, LookClass.CUED, LookClass.SEARCH)
    frames: list[list[LookDemand]] = []
    next_id = 1
    for k, drawn in enumerate(draw_frames):
        looks: list[LookDemand] = []
        for cls_index, dwell_us, due in drawn:
            cls = classes[cls_index]
            deadline = None if cls is LookClass.SEARCH else k + due
            looks.append(LookDemand(next_id, next_id, cls, dwell_us, deadline, 1))
            next_id += 1
        frames.append(looks)
        while looks and _window_load(frames) > MAX_LOAD:
            looks.pop()
    return frames


def _window_load(frames: list[list[LookDemand]]) -> float:
    """The largest load of any `WINDOW` consecutive frames that ends at the last frame."""
    window = frames[-WINDOW:]
    return sum(d.dwell_us + G for looks in window for d in looks) / (len(window) * F)


look_strategy = st.tuples(
    st.integers(0, 3),  # class
    st.integers(1_000, MAX_DWELL_US),  # restricted beyond DEC-027's dwell <= C (see docstring)
    st.integers(1, 6),  # deadline, frames after arrival
)


@given(frames=st.lists(st.lists(look_strategy, max_size=8), min_size=1, max_size=10))
@hyp_settings(max_examples=300, deadline=None, suppress_health_check=[HealthCheck.too_slow])
def test_t2_03_property_no_demand_waits_more_than_age_promote_times_three_frames(
    frames: list[list[tuple[int, int, int]]],
) -> None:
    arrivals = _arrivals(frames)
    result = run_frames(arrivals, len(arrivals) + DRAIN_FRAMES, CFG)
    last = len(arrivals) + DRAIN_FRAMES - 1
    assert result.queue == ()  # after the drain nothing is left waiting
    for look_id in result.arrived:
        assert result.wait_frames(look_id, last) <= MAX_WAIT_FRAMES


@given(gaps=st.lists(st.integers(2, 5), min_size=1, max_size=8))
@hyp_settings(max_examples=100, deadline=None)
def test_t2_03_long_look_property_one_per_two_frames_with_search_waits_at_most_one_frame(
    gaps: list[int],
) -> None:
    """DEC-027 launch-aware bound: 133 430 us looks offered at most one per 2 frames, search
    present every frame: a long look launches at once or one frame later (carry-in <= 26 570)."""
    arrivals: list[list[LookDemand]] = []
    frame, next_id = 0, 1
    for gap in gaps:  # a look every `gap` >= 2 frames; the search look is there every frame
        while len(arrivals) < frame:
            arrivals.append([])
        arrivals.append([_track(next_id, LONG_US, frame + 3)])
        next_id += 1
        frame += gap
    total = frame + 3
    searches = [[_search(1_000 + k)] for k in range(total)]
    merged = [[*(arrivals[k] if k < len(arrivals) else []), *searches[k]] for k in range(total)]
    result = run_frames(merged, total, CFG)
    for look_id, arrived in result.arrived.items():
        if look_id < 1_000:  # the long looks
            assert result.wait_frames(look_id, total - 1) <= 1, (look_id, arrived)
    assert [d for d in result.queue if d.dwell_us == LONG_US] == []


@pytest.mark.parametrize("stream_frames", [5, 15, 40])
def test_t2_03_known_limit_a_wide_search_look_waits_as_long_as_a_confirm_stream_lasts(
    stream_frames: int,
) -> None:
    """The counterexample to DEC-027's `dwell <= C` generator: load stays at 0.67, the wait grows.

    Confirm is never promoted, so one 19 966 us confirm look per frame always goes first and the
    79 835 us search look then ends at 99 901 > F - g = 99 900. Pinned so the Reviewer sees it.
    """
    first = [(0, 19_966, 1), (1, 60_035, 1), (3, 79_835, 1)]
    frames = [[], [], first, *([[(0, 19_966, 1)]] * stream_frames)]
    arrivals = _arrivals(frames)
    total = len(arrivals) + DRAIN_FRAMES + stream_frames
    result = run_frames(arrivals, total, CFG)
    wide_search_id = 3  # the third look of `first`
    assert result.wait_frames(wide_search_id, total - 1) > stream_frames
