"""Carry-in and aging helpers (P04 T3 and T4, DEC-026 rule 5, DEC-027)."""

from __future__ import annotations

import pytest
from tests.golden.tier2_fixture import GT_T2_CONFIG

from srs.domain.tier2.errors import PackInputInvalid
from srs.domain.tier2.model import (
    Deferral,
    DeferReason,
    FramePack,
    LookClass,
    LookDemand,
    promoted_class,
)
from srs.domain.tier2.pack import pack_frame
from srs.domain.tier2.sequence import next_ages, next_carry_in_us

CFG = GT_T2_CONFIG
LONG_US = 133_430


def demand(
    look_id: int, cls: LookClass, dwell_us: int, deadline: int | None, **kw: int
) -> LookDemand:
    return LookDemand(
        look_id, look_id, cls, dwell_us, deadline, kw.get("n_rx", 1), kw.get("age", 0)
    )


def test_the_carry_in_of_the_next_frame_is_the_spill_out_of_this_one() -> None:
    frame_k = pack_frame(0, [demand(1, LookClass.TRACK, LONG_US, 5)], 0, CFG)
    assert frame_k.spill_out_us == 33_430
    assert next_carry_in_us(frame_k) == 33_430
    assert next_carry_in_us(pack_frame(1, [], 0, CFG)) == 0


def test_every_reason_ages_a_deferred_demand_and_a_placed_one_leaves() -> None:
    looks = [
        demand(1, LookClass.TRACK, 60_000, 5),  # placed
        demand(2, LookClass.TRACK, 60_000, 6),  # NO_ROOM: 60 100 + 60 000 > 99 900
        demand(3, LookClass.CUED, 25_000, 7, n_rx=200),  # RX_LIMIT: 200 > 140
        demand(4, LookClass.SEARCH, 20_000, None),
    ]
    pack = pack_frame(0, looks, 0, CFG)
    assert {d.look_id: d.reason for d in pack.deferred} == {
        2: DeferReason.SEARCH_SHARE,  # 60 000 + 60 000 > C = 80 000 with search present
        3: DeferReason.RX_LIMIT,
    }
    queue = next_ages(pack, looks)
    assert [(d.look_id, d.age) for d in queue] == [(2, 1), (3, 1)]
    assert [d.cls for d in queue] == [LookClass.TRACK, LookClass.CUED]  # the class never changes


def test_no_room_ages_too() -> None:
    looks = [demand(n, LookClass.TRACK, 40_000, 5) for n in (1, 2, 3, 4)]
    pack = pack_frame(0, looks, 0, CFG)  # looks 1, 2 in the frame, 3 the spill look, 4 NO_ROOM
    assert [(d.look_id, d.reason) for d in pack.deferred] == [(4, DeferReason.NO_ROOM)]
    assert [(d.look_id, d.age) for d in next_ages(pack, looks)] == [(4, 1)]


def test_aging_accumulates_over_frames_and_promotes_only_the_sort_rank() -> None:
    queue = [demand(9, LookClass.SEARCH, 20_000, None)]
    ages = []
    for frame in range(4):
        pack = FramePack(frame, 0, (), (Deferral(9, DeferReason.NO_ROOM),), 0)
        ages.append((queue[0].age, promoted_class(queue[0].cls, queue[0].age, CFG.age_promote)))
        queue = list(next_ages(pack, queue))
    assert ages == [
        (0, LookClass.SEARCH),
        (1, LookClass.SEARCH),
        (2, LookClass.SEARCH),
        (3, LookClass.CUED),  # DEC-027: deferred 3 frames, ranked cued in frame 4
    ]
    assert queue[0].cls is LookClass.SEARCH  # the original class stays


def test_a_demand_that_was_not_offered_does_not_age_and_is_not_returned() -> None:
    offered = demand(1, LookClass.TRACK, 10_000, 5)
    pack = FramePack(0, 0, (), (Deferral(1, DeferReason.NO_ROOM),), 0)
    assert next_ages(pack, [offered, demand(2, LookClass.TRACK, 10_000, 5)]) == (
        demand(1, LookClass.TRACK, 10_000, 5, age=1),
    )


def test_the_order_is_the_deferral_order_not_the_input_order() -> None:
    looks = [demand(n, LookClass.TRACK, 10_000, 5) for n in (1, 2, 3)]
    pack = FramePack(
        0, 0, (), (Deferral(3, DeferReason.NO_ROOM), Deferral(1, DeferReason.RX_LIMIT)), 0
    )
    assert [d.look_id for d in next_ages(pack, looks)] == [3, 1]
    assert [d.look_id for d in next_ages(pack, looks[::-1])] == [3, 1]


def test_a_deferral_for_a_look_that_was_never_offered_is_a_caller_defect() -> None:
    pack = FramePack(0, 0, (), (Deferral(7, DeferReason.NO_ROOM),), 0)
    with pytest.raises(PackInputInvalid):
        next_ages(pack, [demand(1, LookClass.TRACK, 10_000, 5)])


def test_t4_the_dec_026_worked_case_over_three_frames_through_the_queue() -> None:
    """Frame k: search 0, long look 20 100, spill 53 530. k+1: carry 53 530, first look 53 630, the
    second long look `SEARCH_SHARE`. k+2: carry 0, the second long look launches at 20 100 again."""
    from tests.golden.tier2_sim import run_frames

    def search(look_id: int) -> LookDemand:
        return demand(look_id, LookClass.SEARCH, 20_000, None)

    arrivals = [
        [demand(1, LookClass.TRACK, LONG_US, 5), search(91)],
        [demand(2, LookClass.TRACK, LONG_US, 6), search(92)],
        [search(93)],
    ]
    result = run_frames(arrivals, 3, CFG)
    k, k1, k2 = result.packs
    assert [(p.look_id, p.offset_us) for p in k.placed] == [(91, 0), (1, 20_100)]
    assert (k.carry_in_us, k.spill_out_us) == (0, 53_530)
    assert (k1.carry_in_us, k1.spill_out_us) == (53_530, 0)
    assert [(p.look_id, p.offset_us) for p in k1.placed] == [(92, 53_630)]
    assert [(d.look_id, d.reason) for d in k1.deferred] == [(2, DeferReason.SEARCH_SHARE)]
    assert (k2.carry_in_us, k2.spill_out_us) == (0, 53_530)
    assert [(p.look_id, p.offset_us) for p in k2.placed] == [(93, 0), (2, 20_100)]
    assert result.wait_frames(2, 2) == 1  # it aged one frame in the queue and then launched
