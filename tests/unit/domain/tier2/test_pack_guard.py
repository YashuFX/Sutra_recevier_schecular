"""pack_frame: the DEC-027a no-starvation guard (P04 R1 FIX, FX4).

Starved = age >= `starve_age` (2 x `age_promote`) and placeable whole; protected = a CONFIRM look
of age 0 whose deadline frame is the current one (or earlier). Only the walk order changes.
"""

from __future__ import annotations

from dataclasses import replace

from hypothesis import given, settings
from hypothesis import strategies as st
from tests.unit.domain.tier2.pack_support import (
    CFG,
    C,
    F,
    G,
    demand,
    demand_strategy,
    in_frame_non_search_us,
    offsets,
    reasons,
    search,
    track,
    valid,
)

from srs.domain.tier2.config import Tier2Config
from srs.domain.tier2.model import Deferral, DeferReason, FramePack, LookClass, LookDemand
from srs.domain.tier2.pack import _Walk, is_protected, is_starved, pack_frame, walk_key, walk_order

K = 10  # the frame of the guard tests: deadlines are written as K + n
STARVE = CFG.starve_age


def confirm(look_id: int, dwell_us: int, deadline: int | None = K, age: int = 0) -> LookDemand:
    return demand(look_id, LookClass.CONFIRM, dwell_us, deadline, age=age)


def ids(demands: list[LookDemand]) -> list[int]:
    return [d.look_id for d in demands]


def test_a_starved_search_look_is_walked_first_but_stays_a_search_look() -> None:
    """Age 6 = `starve_age` (DEC-027a): the guard walks the aged search look at offset 0, ahead
    of the track look it would otherwise follow; it is still search (not in the share)."""
    aged = demand(1, LookClass.SEARCH, 20_000, None, age=CFG.starve_age)
    others = [track(2, 30_000, 2), demand(3, LookClass.CUED, 20_000, 4)]
    pack = pack_frame(0, [aged, *others], 0, CFG)
    assert [p.look_id for p in pack.placed] == [1, 2, 3]
    assert offsets(pack) == {1: 0, 2: 20_100, 3: 50_200}
    assert in_frame_non_search_us(pack) == 50_000  # it is still search: not in the share
    huge = demand(1, LookClass.SEARCH, 99_900, None, age=60)
    again = pack_frame(0, [huge, track(2, 1_000, None)], 0, CFG)
    assert [p.look_id for p in again.placed] == [1]  # it never spills or takes the spill slot
    assert offsets(again) == {1: 0}
    assert again.spill_out_us == 0
    assert reasons(again) == {2: DeferReason.NO_ROOM}


def test_starve_age_is_twice_age_promote_and_follows_the_config() -> None:
    assert CFG.starve_age == 6
    assert Tier2Config(F, 0.20, G, 5, 140, 1).starve_age == 10
    assert Tier2Config(F, 0.20, G, 1, 140, 1).starve_age == 2


def test_the_threshold_age_5_walks_in_its_normal_place_and_age_6_after_the_protected_looks() -> (
    None
):
    below = [confirm(1, 10_000), track(2, 20_000, K + 1), search(3, 20_000)]
    below[2] = demand(3, LookClass.SEARCH, 20_000, None, age=STARVE - 1)
    assert not is_starved(below[2], CFG)
    assert ids(walk_order(K, below, CFG)) == ids(sorted(below, key=lambda d: walk_key(d, CFG)))
    assert ids(walk_order(K, below, CFG)) == [1, 2, 3]
    at = [*below[:2], demand(3, LookClass.SEARCH, 20_000, None, age=STARVE)]
    assert is_starved(at[2], CFG)
    assert ids(walk_order(K, at, CFG)) == [1, 3, 2]  # protected 1, starved 3, then the rest
    pack = pack_frame(K, at, 0, CFG)
    assert offsets(pack) == {1: 0, 3: 10_100, 2: 30_200}


def test_a_protected_confirm_look_goes_before_the_starved_look_and_the_others_after_it() -> None:
    starved = demand(9, LookClass.SEARCH, 20_000, None, age=STARVE)
    protected = confirm(1, 10_000, K, 0)  # CONFIRM, age 0, due now
    assert is_protected(K, protected)
    behind = [
        confirm(2, 10_000, K, 1),  # a confirm look already deferred once
        confirm(3, 10_000, K + 1, 0),  # a confirm look with a frame of slack
        track(4, 10_000, K),  # a track look due now
    ]
    assert not any(is_protected(K, d) for d in behind)
    assert is_protected(K, confirm(5, 10_000, K - 3, 0))  # overdue and still first offered
    assert not is_protected(K, demand(6, LookClass.CONFIRM, 10_000, None))  # no deadline
    assert ids(walk_order(K, [*behind, starved, protected], CFG)) == [1, 9, 2, 3, 4]


def test_several_starved_looks_go_oldest_first_then_by_walk_key_and_skip_and_continue() -> None:
    a = demand(1, LookClass.SEARCH, 20_000, None, age=7)
    b = demand(2, LookClass.SEARCH, 60_000, None, age=9)
    c = demand(3, LookClass.SEARCH, 50_000, None, age=8)
    d = demand(4, LookClass.SEARCH, 10_000, None, age=7)  # same age as `a`: the id decides
    assert ids(walk_order(K, [a, b, c, d], CFG)) == [2, 3, 1, 4]
    pack = pack_frame(K, [a, b, c, d], 0, CFG)
    assert offsets(pack) == {2: 0, 1: 60_100, 4: 80_200}  # `c` does not fit and is skipped
    assert reasons(pack) == {3: DeferReason.NO_ROOM}
    tie = [track(7, 1_000, K + 2, age=STARVE), track(8, 1_000, K + 1, age=STARVE)]
    assert ids(walk_order(K, tie, CFG)) == [8, 7]  # same age: the walk key (earlier deadline)


def test_a_starved_search_look_of_99900_us_is_placed_at_offset_0_with_no_carry_in() -> None:
    wide = demand(1, LookClass.SEARCH, F - G, None, age=STARVE)
    rivals = [track(2, 20_000, K), confirm(3, 10_000, K + 1)]
    pack = pack_frame(K, [wide, *rivals], 0, CFG)
    assert offsets(pack) == {1: 0}  # guarantee G
    assert reasons(pack) == {2: DeferReason.NO_ROOM, 3: DeferReason.NO_ROOM}
    assert pack.spill_out_us == 0


def test_a_starved_look_is_walked_first_at_the_carry_in_and_deferred_no_room_if_it_cannot_fit() -> (
    None
):
    fits = demand(1, LookClass.SEARCH, 60_000, None, age=STARVE)
    pack = pack_frame(K, [fits, track(2, 10_000, K)], 20_000, CFG)
    assert offsets(pack) == {1: 20_100, 2: 80_200}  # first at carry-in + g
    too_wide = demand(1, LookClass.SEARCH, F - G, None, age=STARVE)
    refused = pack_frame(K, [too_wide, track(2, 10_000, K)], 20_000, CFG)
    assert reasons(refused) == {1: DeferReason.NO_ROOM}  # 20 100 + 99 900 > F - g
    assert offsets(refused) == {2: 20_100}  # the walk goes on (skip-and-continue)
    # still starved in the next frame, with age + 1 and a carry-in of 0: placed at 0 there
    queue = [d for d in [too_wide] if d.look_id == refused.deferred[0].look_id]
    again = pack_frame(K + 1, [replace(queue[0], age=STARVE + 1)], 0, CFG)
    assert offsets(again) == {1: 0}


def test_a_non_search_long_look_is_never_guarded() -> None:
    long_look = track(1, 90_000, K + 1, age=STARVE + 4)  # dwell > C: it spills, no guard
    assert not is_starved(long_look, CFG)
    starved = demand(9, LookClass.SEARCH, 10_000, None, age=STARVE)
    other = track(2, 5_000, K + 2)
    assert ids(walk_order(K, [long_look, other, starved], CFG)) == [9, 1, 2]  # normal place
    assert ids(walk_order(K, [long_look, other], CFG)) == [1, 2]
    edge = track(3, C, K + 1, age=STARVE)
    assert is_starved(edge, CFG)  # dwell == C is placeable whole: guarded
    assert not is_starved(track(4, C + 1, K + 1, age=STARVE), CFG)


def test_a_starved_non_search_look_is_charged_to_the_share_and_a_starved_search_look_is_not() -> (
    None
):
    starved_track = track(1, C, K, age=STARVE)
    pack = pack_frame(K, [starved_track, track(2, 1_000, K), search(9, 10_000)], 0, CFG)
    assert offsets(pack) == {1: 0, 9: C + G}
    assert reasons(pack) == {2: DeferReason.SEARCH_SHARE}  # C already used: charged to the share
    wide = demand(1, LookClass.SEARCH, F - G, None, age=STARVE)
    alone = pack_frame(K, [wide], 0, CFG)
    assert in_frame_non_search_us(alone) == 0  # not in the share
    assert alone.spill_out_us == 0  # never spills


def reference_pack(k: int, demands: list[LookDemand], carry: int, cfg: Tier2Config) -> FramePack:
    """DEC-026 without the guard: the walk in plain `walk_key` order (a copy of the old loop)."""
    search_present = any(d.cls is LookClass.SEARCH for d in demands)
    walk = _Walk.start(cfg, carry, search_present)
    for d in sorted(demands, key=lambda x: walk_key(x, cfg)):
        reason = walk.offer(d)
        if reason is not None:
            walk.deferred.append(Deferral(d.look_id, reason))
    spill_out = walk.finish()
    return FramePack(k, carry, tuple(walk.placed), tuple(walk.deferred), spill_out)


young_strategy = st.builds(
    LookDemand,
    look_id=st.integers(min_value=1, max_value=10_000),
    task_id=st.integers(min_value=1, max_value=10_000),
    cls=st.sampled_from(list(LookClass)),
    dwell_us=st.integers(min_value=1_000, max_value=159_000),
    deadline_frame=st.one_of(st.none(), st.integers(min_value=1, max_value=50)),
    n_rx=st.integers(min_value=0, max_value=20),
    age=st.integers(min_value=0, max_value=STARVE - 1),
)


@settings(max_examples=300, deadline=None)
@given(
    demands=st.lists(young_strategy, max_size=25),
    carry=st.integers(min_value=0, max_value=C),
    frame_k=st.integers(min_value=0, max_value=50),
)
def test_property_no_fire_invariance_the_guard_changes_nothing_below_starve_age(
    demands: list[LookDemand], carry: int, frame_k: int
) -> None:
    offered = valid(demands)
    assert walk_order(frame_k, offered, CFG) == sorted(offered, key=lambda d: walk_key(d, CFG))
    assert pack_frame(frame_k, offered, carry, CFG) == reference_pack(frame_k, offered, carry, CFG)


@settings(max_examples=300, deadline=None)
@given(
    demands=st.lists(demand_strategy, max_size=20),
    frame_k=st.integers(min_value=0, max_value=50),
)
def test_property_guarantee_g_the_oldest_starved_look_is_placed_at_offset_0(
    demands: list[LookDemand], frame_k: int
) -> None:
    """DEC-027a rule 6: carry-in 0, nothing protected, rx within the limit: offset 0."""
    offered = [replace(d, n_rx=1) for d in valid(demands)]
    starved = [d for d in offered if is_starved(d, CFG)]
    if not starved or any(is_protected(frame_k, d) for d in offered):
        return
    oldest = sorted(starved, key=lambda d: (-d.age, walk_key(d, CFG)))[0]
    pack = pack_frame(frame_k, offered, 0, CFG)
    assert offsets(pack)[oldest.look_id] == 0
