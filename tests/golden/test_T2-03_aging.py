"""T2-03: aging. Golden source: GT_CORE.md (T2-03), DEC-027, DEC-027a.

"One search look deferred `NO_ROOM` in 3 frames running: in frame 4 it is ranked as `cued`; a
property test: at offered load <= 0.8 no demand waits more than `age_promote` x 3 frames."

**The property** (DEC-027a rule 7 as restated by DEC-027b): a **burst** property. For arrivals
over at most 10 consecutive frames (the generator's `max_size=10`) at offered load <= 0.8
averaged over every `age_promote`-frame window (search included), after which nothing new
arrives and the queue drains, no demand waits more than 3 x `age_promote` = 9 frames, for search
dwell 1 000 ... F - g = 99 900 us and non-search dwell 1 000 ... C = 80 000 us (the default
waveform table's 10-pulse dwells are drawn too), any class, deadline 0 ... 6 frames after arrival
(a confirm look 1 ... 6). The bound is a budget: 2 x `age_promote` frames of normal aging (a
search look is a track look at age 6) plus `age_promote` frames for the no-starvation guard's own
queue. It is asserted by the property, not proven in closed form; the guard's guarantee G (the
oldest starved look goes at offset 0 when nothing protected stands in front of it) is exact, is
unit-tested and is not limited to bursts. The bound is **not** a steady-state guarantee and does
not say that a load <= 0.8 or the Tier 1 occupancy cap of 0.70 is schedulable in Tier 2.

**Why the guard exists** (P04-R1-F01 / PH01): without it the load average cannot see
fragmentation. A look wider than W(1 - L)F/(W - 1) - g = 29 900 us can wait as long as a
higher-ranked stream lasts although the load is <= 0.8 (a search look of 66 720 us behind one
33 360 us track look per frame, 83 400 us behind 16 680 us; search 40 000 us behind two confirm
looks of 29 901 us). Confirm is never promoted, so aging alone cannot help; DEC-027a walks a
look that is `starve_age` = 2 x `age_promote` frames old ahead of the rest.

**The three exclusions** (DEC-027a rule 8, extended by DEC-027b), not covered by the bound:
1. A stream of CONFIRM looks each first offered in its own deadline frame (age 0, deadline = k)
   keeps priority: it is protected from the guard (the last chance of its M-of-N window), so a
   look behind it waits as long as that stream leaves no room. Pinned by
   `test_t2_03_exclusion_a_...`; the generator never draws a confirm look due in its arrival
   frame.
2. Non-search long looks (dwell > C), covered by the launch-aware property below (a stream of
   2000 km looks, one per two frames at most, waits at most one frame): a 133 430 us look can
   launch only when the carry-in is at most 26 570 us (DEC-026 rule 7).
3. Sustained streams of looks that cannot share a frame (DEC-027b): looks wider than
   (F - 2g) / 2 = 49 900 us never pair (2 x 49 901 + g > F - g), and with search present two
   non-search looks whose sum exceeds C cannot pair either. Such a stream is served at most one
   look per frame whatever the order, so a sustained arrival rate above that is unstable at a
   time-load of about 0.5 + e. This is the bin-packing limit of a non-pre-emptive frame packer,
   not an ordering defect; the guard cannot fix it and Tier 1 admission (P07) must prevent it.
   Pinned by `test_t2_03_exclusion_iii_...` (Physics case A: wait 10 after 30 frames, 20 after 60,
   at window load 0.667).

Load is sum(dwell + g) / F over the demands that arrive in any `age_promote` consecutive frames,
search included.
"""

from __future__ import annotations

import pytest
from hypothesis import HealthCheck, given
from hypothesis import settings as hyp_settings
from hypothesis import strategies as st
from tests.fixtures.waveforms import DEFAULT_TABLE
from tests.golden.tier2_fixture import GT_T2_CONFIG
from tests.golden.tier2_sim import RunResult, run_frames

from srs.domain.orbit.waveform import dwell_us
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
N_PULSES = 10  # a candidate look (Tier 1 default, DEC-023)
TABLE_DWELLS = (
    tuple(  # the default waveform table's 10-pulse dwells (= Settings().waveform_table())
        dwell_us(entry.waveform_id, N_PULSES, DEFAULT_TABLE) for entry in DEFAULT_TABLE.classes
    )
)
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
    looks from the end of each frame until every `WINDOW`-frame window is at most `MAX_LOAD`.

    The dwell is capped per class (search <= F - g, non-search <= C: every look can be placed
    whole), a confirm look is due at least one frame after it arrives (offset 0 is the protected
    exclusion, DEC-027a rule 8) and a search look has no deadline.
    """
    classes = (LookClass.CONFIRM, LookClass.TRACK, LookClass.CUED, LookClass.SEARCH)
    frames: list[list[LookDemand]] = []
    next_id = 1
    for k, drawn in enumerate(draw_frames):
        looks: list[LookDemand] = []
        for cls_index, wanted_us, due in drawn:
            cls = classes[cls_index]
            dwell = min(wanted_us, F - G if cls is LookClass.SEARCH else C)
            deadline = None if cls is LookClass.SEARCH else k + max(due, int(cls is classes[0]))
            looks.append(LookDemand(next_id, next_id, cls, dwell, deadline, 1))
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
    st.one_of(st.integers(1_000, F - G), st.sampled_from(TABLE_DWELLS)),  # capped per class
    st.integers(0, 6),  # deadline, frames after arrival (a confirm look: 1 ... 6)
)


@given(frames=st.lists(st.lists(look_strategy, max_size=8), min_size=1, max_size=10))
@hyp_settings(max_examples=500, deadline=None, suppress_health_check=[HealthCheck.too_slow])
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


# ---- regression and exclusion cases of DEC-027a (P04-R1-F01 / PH01) --------------------------


def _stream_run(
    search_us: int, stream: list[list[LookDemand]], extra: int = DRAIN_FRAMES
) -> tuple[RunResult, int]:
    """One search look (id 1) offered at frame 0 behind a stream; returns the run and its wait."""
    arrivals = [list(frame) for frame in stream]
    arrivals[0].append(LookDemand(1, 1, LookClass.SEARCH, search_us, None, 1))
    total = len(arrivals) + extra
    result = run_frames(arrivals, total, CFG)
    return result, result.wait_frames(1, total - 1)


def _per_frame(
    frames: int, cls: LookClass, dwells: tuple[int, ...], offset: int
) -> list[list[LookDemand]]:
    """`dwells` looks every frame for `frames` frames, each due `offset` frames after arrival."""
    return [
        [
            LookDemand(10_000 + 10 * k + n, 1, cls, dwell, k + offset, 1)
            for n, dwell in enumerate(dwells)
        ]
        for k in range(frames)
    ]


def _max_full_window_load(frames: list[list[LookDemand]]) -> float:
    """The largest load of any `WINDOW` consecutive frames of the run."""
    return max(
        sum(d.dwell_us + G for window in frames[i : i + WINDOW] for d in window) / (WINDOW * F)
        for i in range(len(frames) - WINDOW + 1)
    )


@pytest.mark.parametrize("offset", [0, 1])
@pytest.mark.parametrize(
    ("search_us", "stream_us"), [(66_720, 33_360), (83_400, 16_680)], ids=["case_A", "case_B"]
)
def test_t2_03_reviewer_cases_a_search_look_behind_a_track_stream_waits_starve_age(
    search_us: int, stream_us: int, offset: int
) -> None:
    """P04-R1-F01: the search look of the 1000 / 1250 km class beside one track look per frame
    never fits (stream + g + search > F - g) and track is promoted past it; the guard places it
    at `starve_age` = 6 frames, however the stream is dated."""
    stream = _per_frame(40, LookClass.TRACK, (stream_us,), offset)
    assert stream_us + G + search_us > F - G  # the pair never fits in one frame
    result, wait = _stream_run(search_us, stream)
    assert wait == CFG.starve_age == 6
    assert result.queue == ()
    assert _max_full_window_load(stream) <= MAX_LOAD


@pytest.mark.parametrize(
    ("search_us", "confirm_us"), [(40_000, 29_901), (30_000, 34_881)], ids=["cx40k", "cx30k"]
)
def test_t2_03_physics_cx40k_search_look_behind_two_confirm_looks_per_frame(
    search_us: int, confirm_us: int
) -> None:
    """Physics PH01: search 40 000 beside two 29 901 confirm looks (30 000 beside 2 x 34 881) per
    frame, due one frame after arrival, 10 frames: it waited 10 > 9 before the guard. The confirm
    dwell 34 881 is the largest that keeps the window load with the search look <= 0.8 and still
    leaves the three unpairable (30 000 + 2 x (34 881 + 100) + 100 = 100 062 > 99 900)."""
    stream = _per_frame(10, LookClass.CONFIRM, (confirm_us, confirm_us), 1)
    assert search_us + 2 * (confirm_us + G) + G > F - G  # the three never fit in one frame
    result, wait = _stream_run(search_us, stream)
    assert wait <= MAX_WAIT_FRAMES
    assert result.queue == ()
    with_search = [list(looks) for looks in stream]
    with_search[0].append(LookDemand(1, 1, LookClass.SEARCH, search_us, None, 1))
    assert _max_full_window_load(with_search) <= MAX_LOAD  # the search look included (DEC-027)


@pytest.mark.parametrize("stream_frames", [5, 15, 40])
def test_t2_03_the_old_known_limit_case_now_waits_at_most_three_age_promote(
    stream_frames: int,
) -> None:
    """The Developer's P04 S2 counterexample (once pinned as a known limit): a 79 835 us search
    look behind one 19 966 us confirm look per frame, due one frame after arrival (19 966 + 100 +
    79 835 = 99 901 > F - g). The guard places it after 6 to 7 frames."""
    first = [(0, 19_966, 1), (1, 60_035, 1), (3, 79_835, 1)]
    frames = [[], [], first, *([[(0, 19_966, 1)]] * stream_frames)]
    arrivals = _arrivals(frames)
    total = len(arrivals) + DRAIN_FRAMES + stream_frames
    result = run_frames(arrivals, total, CFG)
    wide_search_id = 3  # the third look of `first`
    assert result.wait_frames(wide_search_id, total - 1) <= MAX_WAIT_FRAMES
    assert result.queue == ()


@pytest.mark.parametrize("stream_frames", [5, 15, 40])
def test_t2_03_exclusion_a_confirm_stream_due_in_its_own_frame_keeps_priority(
    stream_frames: int,
) -> None:
    """DEC-027a rule 8 (i): a confirm look first offered in its own deadline frame (age 0,
    deadline = k) is protected from the guard, so the 79 835 us search look behind one 19 966 us
    such look per frame (99 901 > F - g) waits as long as the stream lasts: the stream is the
    arrival frame plus `stream_frames` more, and the search look goes in the frame after it."""
    length = stream_frames + 1
    stream = _per_frame(length, LookClass.CONFIRM, (19_966,), 0)
    result, wait = _stream_run(79_835, stream, extra=length + DRAIN_FRAMES)
    assert wait > stream_frames
    assert _max_full_window_load(stream) <= MAX_LOAD  # the load alone does not bound it
    assert 1 not in {p.look_id for pack in result.packs[:length] for p in pack.placed}


def test_t2_03_protecting_every_due_look_would_starve_but_the_first_offer_rule_waits_six() -> None:
    """DEC-027a rule 5: two confirm looks per frame, Z 59 899 and Y 19 901 (due one frame after
    arrival), one extra Y in frame 0 to start the chain, an 80 000 us search look at frame 0. Y is
    deferred every frame and is due the next one; protecting it too (every due look) would keep
    the search look out for the whole stream, the first-offer rule places it at wait 6."""
    stream = _per_frame(40, LookClass.CONFIRM, (59_899, 19_901), 1)
    stream[0].append(LookDemand(9_999, 1, LookClass.CONFIRM, 19_901, 1, 1))
    assert 19_901 + G + 80_000 > F - G  # behind a Y the search look never fits
    result, wait = _stream_run(80_000, stream)
    assert wait == CFG.starve_age
    assert result.queue == ()


@pytest.mark.parametrize("arrival_frames", [30, 60])
def test_t2_03_exclusion_iii_a_sustained_stream_of_looks_that_cannot_share_a_frame_backs_up(
    arrival_frames: int,
) -> None:
    """DEC-027b exclusion (iii), Physics case A (P04-R2-PH06): search looks of 49 901 us arriving
    1, 1, 2 per frame (4 per 3 frames) for `arrival_frames` frames, then a drain. Two of them never
    share a frame (2 x 49 901 + g = 99 902 > F - g), so one is served per frame whatever the order
    and the backlog grows linearly (worst wait 10 after 30 frames, 20 after 60) although every
    `age_promote`-frame window carries a load of only 0.667 <= 0.8: bound B is a burst property
    and this stream is outside it. Not an ordering defect: the guard cannot fix it."""
    # the narrowest search look that cannot pair with a copy of itself:
    wide_us = (F - 2 * G) // 2 + 1
    assert 2 * wide_us + G > F - G  # so at most one per frame
    next_id = 1
    arrivals: list[list[LookDemand]] = []
    for k in range(arrival_frames):
        looks = []
        for _ in range((1, 1, 2)[k % 3]):
            looks.append(LookDemand(next_id, next_id, LookClass.SEARCH, wide_us, None, 1))
            next_id += 1
        arrivals.append(looks)
    assert _max_full_window_load(arrivals) <= MAX_LOAD
    result = run_frames(arrivals, arrival_frames + DRAIN_FRAMES, CFG)
    last = arrival_frames + DRAIN_FRAMES - 1
    worst = max(result.wait_frames(look_id, last) for look_id in result.arrived)
    assert worst > MAX_WAIT_FRAMES
    assert result.queue == ()  # it does drain once the arrivals stop
