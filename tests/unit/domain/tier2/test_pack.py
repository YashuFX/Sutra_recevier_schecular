"""pack_frame: every DEC-026 rule, the D7 case and the launch bound (P04 T2, S1).

The golden values (T2-01, 02, 04, 05, 06) are in tests/golden; these tests cover the rules the
goldens do not pin: search never spills, skip-and-continue, spill chosen then only search, the
boundary guard, the placeable limit, aging rank, determinism and the properties.
"""

from __future__ import annotations

import random

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from tests.golden.tier2_fixture import GT_T2_CONFIG

from srs.domain.tier2.config import Tier2Config
from srs.domain.tier2.errors import PackInputInvalid, PackInvariantError
from srs.domain.tier2.model import DeferReason, FramePack, LookClass, LookDemand
from srs.domain.tier2.pack import _Walk, first_offset_us, pack_frame

CFG = GT_T2_CONFIG
F, G, C = 100_000, 100, 80_000
LONG_US = 133_430  # 10 x PRI 13343: the 2000 km class (DEC-023)


def demand(
    look_id: int,
    cls: LookClass,
    dwell_us: int,
    deadline: int | None = 5,
    n_rx: int = 1,
    age: int = 0,
) -> LookDemand:
    return LookDemand(look_id, look_id, cls, dwell_us, deadline, n_rx, age)


def track(look_id: int, dwell_us: int, deadline: int | None = 5, **kw: int) -> LookDemand:
    return demand(look_id, LookClass.TRACK, dwell_us, deadline, **kw)


def search(look_id: int, dwell_us: int) -> LookDemand:
    return demand(look_id, LookClass.SEARCH, dwell_us, None)


def offsets(pack: FramePack) -> dict[int, int]:
    return {p.look_id: p.offset_us for p in pack.placed}


def reasons(pack: FramePack) -> dict[int, DeferReason]:
    return {d.look_id: d.reason for d in pack.deferred}


# ---- D7 (DEC-026 worked case): the long look goes after the search share -----------------------


def test_d7_long_look_after_the_search_share_over_three_frames() -> None:
    long_look, other_long = track(1, LONG_US), track(2, LONG_US)
    frame_k = pack_frame(0, [long_look, search(9, 20_000)], 0, CFG)
    assert offsets(frame_k) == {9: 0, 1: 20_100}  # search at 0, the long look after it
    assert frame_k.spill_out_us == 53_530
    assert F - 20_100 == 79_900  # in-frame part <= C
    assert frame_k.deferred == ()

    frame_k1 = pack_frame(1, [other_long, search(9, 20_000)], frame_k.spill_out_us, CFG)
    assert frame_k1.carry_in_us == 53_530
    assert offsets(frame_k1) == {9: 53_630}  # search placed 53 630 to 73 630
    assert F - 53_630 - 20_000 > 0
    assert reasons(frame_k1) == {2: DeferReason.SEARCH_SHARE}  # 26 470 < 53 430
    assert C - 53_530 == 26_470  # the non-search room of frame k+1
    assert frame_k1.spill_out_us == 0

    frame_k2 = pack_frame(2, [other_long, search(9, 20_000)], frame_k1.spill_out_us, CFG)
    assert offsets(frame_k2) == {9: 0, 2: 20_100}  # carry 0: same as frame k
    assert frame_k2.spill_out_us == 53_530


def test_d7_the_same_long_look_without_search_goes_at_0_and_spills_33430() -> None:
    frame_k = pack_frame(0, [track(1, LONG_US)], 0, CFG)
    assert offsets(frame_k) == {1: 0}
    assert frame_k.spill_out_us == 33_430
    frame_k1 = pack_frame(1, [track(2, 10_000)], frame_k.spill_out_us, CFG)
    assert offsets(frame_k1) == {2: 33_530}


def test_the_share_holds_in_both_frames_of_the_long_look_case() -> None:
    frame_k = pack_frame(0, [track(1, LONG_US), search(9, 20_000)], 0, CFG)
    assert in_frame_non_search_us(frame_k) <= C
    frame_k1 = pack_frame(1, [search(9, 20_000)], frame_k.spill_out_us, CFG)
    assert in_frame_non_search_us(frame_k1) <= C


# ---- N-A7: the launch bound ------------------------------------------------------------------


def test_a_2000_km_look_launches_only_when_the_carry_in_is_at_most_26570() -> None:
    at_bound = pack_frame(0, [track(1, LONG_US), search(9, 20_000)], 26_570, CFG)
    assert 1 in offsets(at_bound)
    assert at_bound.spill_out_us <= C
    over = pack_frame(0, [track(1, LONG_US), search(9, 20_000)], 26_571, CFG)
    assert reasons(over) == {1: DeferReason.SEARCH_SHARE}
    assert 9 in offsets(over)


# ---- rule 2: a search look never spills; rule 6: the boundary guard ---------------------------


def test_a_search_look_never_spills_and_never_takes_the_spill_slot() -> None:
    pack = pack_frame(0, [track(1, 50_000), search(2, 49_000), search(3, 20_000)], 0, CFG)
    assert offsets(pack) == {1: 0, 2: 50_100}  # ends 99 100 <= F - g
    assert reasons(pack) == {3: DeferReason.NO_ROOM}
    assert all(p.end_us <= F - G for p in pack.placed)
    assert pack.spill_out_us == 0


def test_a_search_look_longer_than_the_frame_minus_the_guard_is_refused() -> None:
    pack = pack_frame(0, [search(1, F - G)], 0, CFG)
    assert offsets(pack) == {1: 0}
    with pytest.raises(PackInputInvalid, match="search dwell"):
        pack_frame(0, [search(1, F - G + 1)], 0, CFG)


def test_a_look_ending_in_the_last_guard_is_no_room_and_one_ending_at_99900_is_placed() -> None:
    """N-A5: A 49 900 at 0, then B 49 950 would end at 99 950 > 99 900."""
    refused = pack_frame(0, [track(1, 49_900), track(2, 49_950)], 0, CFG)
    assert offsets(refused) == {1: 0}
    assert reasons(refused) == {2: DeferReason.NO_ROOM}
    placed = pack_frame(0, [track(1, 49_900), track(2, 49_900)], 0, CFG)
    assert offsets(placed) == {1: 0, 2: 50_000}
    assert placed.placed[-1].end_us == F - G


# ---- rule 4: skip-and-continue, then only search after the spill look -------------------------


def test_every_deferral_is_skip_and_continue() -> None:
    """T2-01 shape: the cued look is deferred SEARCH_SHARE, the later search look is placed."""
    pack = pack_frame(
        0,
        [track(1, 70_000, 2), demand(2, LookClass.CUED, 25_000, 2), search(3, 20_000)],
        0,
        CFG,
    )
    assert reasons(pack) == {2: DeferReason.SEARCH_SHARE}
    assert offsets(pack) == {1: 0, 3: 70_100}


def test_after_the_spill_look_is_chosen_only_search_looks_are_placed_in_front_of_it() -> None:
    long_look, later = track(1, LONG_US, 2), track(2, 5_000, 3)
    pack = pack_frame(0, [long_look, later, search(8, 10_000), search(9, 10_000)], 0, CFG)
    assert reasons(pack) == {2: DeferReason.NO_ROOM}  # non-search after the spill look
    assert [p.look_id for p in pack.placed] == [8, 9, 1]  # search in front, the spill look last
    assert pack.placed[-1].offset_us == 20_200
    assert pack.spill_out_us == LONG_US - (F - 20_200)


def test_the_spill_look_is_the_last_in_time_and_the_only_one_to_cross_the_boundary() -> None:
    pack = pack_frame(0, [track(1, 60_000, 2), track(2, 60_000, 3), track(3, 60_000, 4)], 0, CFG)
    assert [p.end_us > F for p in pack.placed] == [False, True]


def test_the_search_look_before_the_spill_must_leave_the_reserve() -> None:
    """A search look that would push the long look below its reserve is NO_ROOM (u + dwell + g)."""
    pack = pack_frame(0, [track(1, LONG_US, 2), search(2, 47_000)], 0, CFG)
    # reserve r = 53 430: the search look would end at 47 000, +g 47 100 > F - r = 46 570
    assert reasons(pack) == {2: DeferReason.NO_ROOM}
    # the long look starts as early as the share allows, F - (K - n) = 20 000: the minimum spill
    assert offsets(pack) == {1: 20_000}
    assert pack.spill_out_us == LONG_US - (F - 20_000)


# ---- rx counting, share, spill off -------------------------------------------------------------


def test_the_spill_look_counts_its_rx_and_rx_limit_is_checked_first() -> None:
    cfg = Tier2Config(F, 0.20, G, 3, 10, 1)
    pack = pack_frame(0, [track(1, LONG_US, 2, n_rx=7), track(2, 1_000, 3, n_rx=7)], 0, cfg)
    assert reasons(pack) == {2: DeferReason.RX_LIMIT}  # 7 + 7 > 10 beats the spill NO_ROOM
    assert offsets(pack) == {1: 0}


def test_search_is_not_part_of_the_non_search_share_and_guards_are_not_counted() -> None:
    pack = pack_frame(0, [track(1, 40_000, 2), track(2, 39_900, 3), search(3, 10_000)], 0, CFG)
    assert in_frame_non_search_us(pack) == 79_900  # <= C although the cursor is past it
    assert offsets(pack) == {1: 0, 2: 40_100, 3: 80_100}


def test_a_demand_above_c_with_spill_off_is_no_room() -> None:
    cfg = Tier2Config(F, 0.20, G, 3, 140, 0)
    pack = pack_frame(0, [track(1, 90_000), search(2, 1_000)], 0, cfg)
    assert reasons(pack) == {1: DeferReason.NO_ROOM}
    assert offsets(pack) == {2: 0}
    lone = pack_frame(0, [track(1, 120_000)], 0, cfg)  # no search: ends past F, no spill allowed
    assert reasons(lone) == {1: DeferReason.NO_ROOM}


def test_with_no_search_there_is_no_cap_and_s_equal_zero_means_no_cap() -> None:
    pack = pack_frame(0, [track(1, 40_000, 2), track(2, 40_000, 3), track(3, 19_000, 4)], 0, CFG)
    assert offsets(pack) == {1: 0, 2: 40_100, 3: 80_200}  # 99 000 of non-search, no search present
    no_cap = Tier2Config(F, 0.0, G, 3, 140, 1)
    capped = pack_frame(0, [track(1, 90_000, 2), search(2, 1_000)], 0, no_cap)
    assert offsets(capped) == {1: 0, 2: 90_100}  # C = F: 90 000 non-search is allowed


# ---- input validation (rule 7) and carry-in ----------------------------------------------------


def test_a_non_search_look_over_two_caps_is_refused_and_one_at_the_limit_is_accepted() -> None:
    pack = pack_frame(0, [track(1, 159_900)], 0, CFG)  # 159 900 + g = 2C
    assert pack.spill_out_us == 59_900
    with pytest.raises(PackInputInvalid, match="never placeable"):
        pack_frame(0, [track(1, 159_901)], 0, CFG)


@pytest.mark.parametrize("carry", [-1, 80_001])
def test_a_carry_in_outside_zero_to_c_is_refused(carry: int) -> None:
    with pytest.raises(PackInputInvalid, match="carry_in_us"):
        pack_frame(0, [], carry, CFG)


def test_a_duplicate_look_id_is_refused() -> None:
    with pytest.raises(PackInputInvalid, match="look_id"):
        pack_frame(0, [track(1, 1_000), track(1, 2_000)], 0, CFG)


def test_an_empty_frame_is_a_pack_with_nothing_in_it() -> None:
    pack = pack_frame(7, [], 0, CFG)
    assert (pack.frame_k, pack.placed, pack.deferred, pack.spill_out_us) == (7, (), (), 0)
    assert first_offset_us(0, CFG) == 0
    assert first_offset_us(33_300, CFG) == 33_400


# ---- order inside a class ----------------------------------------------------------------------


def test_edf_then_older_then_id_and_dated_before_undated() -> None:
    pack = pack_frame(
        0,
        [
            track(5, 1_000, 9),
            track(4, 1_000, 3),
            track(3, 1_000, None),
            track(2, 1_000, 3, age=2),
            track(1, 1_000, 3, age=2),
        ],
        0,
        CFG,
    )
    assert [p.look_id for p in pack.placed] == [1, 2, 4, 5, 3]


def test_an_aged_search_look_sorts_ahead_but_stays_a_search_look() -> None:
    fresh = demand(1, LookClass.SEARCH, 20_000, None)
    aged = demand(1, LookClass.SEARCH, 20_000, None, age=6)  # promoted to track rank
    others = [track(2, 30_000, 2), demand(3, LookClass.CUED, 20_000, 4)]
    assert [p.look_id for p in pack_frame(0, [fresh, *others], 0, CFG).placed] == [2, 3, 1]
    pack = pack_frame(0, [aged, *others], 0, CFG)
    assert [p.look_id for p in pack.placed] == [2, 1, 3]  # ahead of the cued look
    assert in_frame_non_search_us(pack) == 50_000  # it is still search: not in the share
    huge = demand(1, LookClass.SEARCH, 99_900, None, age=60)
    again = pack_frame(0, [huge, track(2, 1_000, None)], 0, CFG)
    assert [p.look_id for p in again.placed] == [1]  # it never spills or takes the spill slot
    assert reasons(again) == {2: DeferReason.NO_ROOM}


def test_a_broken_invariant_is_a_typed_defect_not_a_deferral() -> None:
    """Unreachable through `pack_frame` (the walk guarantees them); the check is the safety net."""
    walk = _Walk.start(CFG, 0, search_present=True)
    walk._check_invariants(20_000, 53_430)  # the DEC-026 numbers: fine
    with pytest.raises(PackInvariantError, match="outside the frame"):
        walk._check_invariants(F, 1)
    with pytest.raises(PackInvariantError, match="exceeds C"):
        walk._check_invariants(20_000, C + 1)
    walk.non_search_us = 1
    with pytest.raises(PackInvariantError, match="share"):
        walk._check_invariants(20_000, 1)  # 1 + 80 000 > K = C


# ---- properties --------------------------------------------------------------------------------


def in_frame_non_search_us(pack: FramePack, config: Tier2Config = CFG) -> int:
    """Rule 1: the carry-in plus the in-frame part of every non-search look."""
    inside = sum(
        min(p.end_us, config.frame_us) - p.offset_us
        for p in pack.placed
        if p.cls is not LookClass.SEARCH
    )
    return pack.carry_in_us + inside


demand_strategy = st.builds(
    LookDemand,
    look_id=st.integers(min_value=1, max_value=10_000),
    task_id=st.integers(min_value=1, max_value=10_000),
    cls=st.sampled_from(list(LookClass)),
    dwell_us=st.integers(min_value=1_000, max_value=159_000),
    deadline_frame=st.one_of(st.none(), st.integers(min_value=1, max_value=50)),
    n_rx=st.integers(min_value=0, max_value=20),
    age=st.integers(min_value=0, max_value=12),
)


def valid(demands: list[LookDemand]) -> list[LookDemand]:
    """Unique ids and dwells the placeable limit allows (the generator may break either)."""
    seen: dict[int, LookDemand] = {d.look_id: d for d in demands}
    return [
        d
        for d in seen.values()
        if (d.dwell_us <= F - G if d.cls is LookClass.SEARCH else d.dwell_us + G <= 2 * C)
    ]


@settings(max_examples=300, deadline=None)
@given(
    demands=st.lists(demand_strategy, max_size=25),
    carry=st.integers(min_value=0, max_value=C),
    spill_on=st.sampled_from([0, 1]),
)
def test_property_every_dec_026_invariant_holds_for_any_input(
    demands: list[LookDemand], carry: int, spill_on: int
) -> None:
    cfg = Tier2Config(F, 0.20, G, 3, 60, spill_on)
    offered = valid(demands)
    pack = pack_frame(3, offered, carry, cfg)
    search_present = any(d.cls is LookClass.SEARCH for d in offered)
    # every demand is placed or deferred exactly once
    accounted = sorted([p.look_id for p in pack.placed] + [d.look_id for d in pack.deferred])
    assert accounted == sorted(d.look_id for d in offered)
    # time order, guards, no overlap, the first offset after the carry-in
    cursor = first_offset_us(carry, cfg)
    for p in pack.placed:
        assert p.offset_us >= cursor
        cursor = p.end_us + G
    # at most one look crosses the boundary, it is the last, and never a search look
    crossing = [p for p in pack.placed if p.end_us > F]
    assert len(crossing) <= spill_on
    assert pack.spill_out_us == (crossing[0].end_us - F if crossing else 0)
    assert all(p.cls is not LookClass.SEARCH for p in crossing)
    assert all(p.end_us <= F - G for p in pack.placed if p not in crossing)
    assert pack.spill_out_us <= C
    # the share and the receive limit
    if search_present:
        assert in_frame_non_search_us(pack, cfg) <= C
    assert sum(p.n_rx for p in pack.placed) <= cfg.max_rx_per_frame
    # nothing non-search is placed after the spill look was chosen (it is last in time)
    assert not crossing or pack.placed[-1] is crossing[0]


@settings(max_examples=200, deadline=None)
@given(demands=st.lists(demand_strategy, max_size=20), seed=st.integers(0, 2**16))
def test_property_the_order_of_the_demands_does_not_change_the_pack(
    demands: list[LookDemand], seed: int
) -> None:
    offered = valid(demands)
    shuffled = list(offered)
    random.Random(seed).shuffle(shuffled)  # noqa: S311 -- seeded shuffle, not security
    assert pack_frame(1, offered, 0, CFG) == pack_frame(1, shuffled, 0, CFG)


@settings(max_examples=100, deadline=None)
@given(
    frames=st.lists(st.lists(demand_strategy, max_size=8), min_size=2, max_size=6),
)
def test_property_the_carry_in_chain_keeps_the_share_in_every_frame(
    frames: list[list[LookDemand]],
) -> None:
    carry = 0
    for k, raw in enumerate(frames):
        offered = [*valid(raw), search(20_000, 5_000)]  # search present in every frame
        pack = pack_frame(k, offered, carry, CFG)
        assert in_frame_non_search_us(pack) <= C
        assert pack.carry_in_us == carry
        carry = pack.spill_out_us
