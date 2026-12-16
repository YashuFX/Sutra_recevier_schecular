"""pack_frame: the three exact DEC-026 boundaries no earlier test pinned (P04-R1-F02).

Each test puts a look exactly on the limit (placed or spilled) and one microsecond over it
(deferred): they kill the three mutants of `pack.py` that survived the round-1 review.
"""

from __future__ import annotations

from tests.unit.domain.tier2.pack_support import (
    CFG,
    C,
    F,
    offsets,
    reasons,
    search,
    track,
)

from srs.domain.tier2.model import DeferReason
from srs.domain.tier2.pack import pack_frame

# ---- F02: the three DEC-026 boundaries no test pinned (P04-R1-F02) -----------------------------


def test_the_spill_look_takes_the_slot_when_the_cursor_is_exactly_f_minus_its_reserve() -> None:
    """`_take_spill`: u > F - r. Without search a 80 001 us look has r = 1: behind a look that
    ends at 99 899 (cursor 99 999 = F - r) its in-frame part is exactly r and spill_out exactly
    C; behind one that ends at 99 900 (cursor F, F - r + 1) it is `NO_ROOM`."""
    at_limit = pack_frame(0, [track(1, 99_899, 1), track(2, C + 1, 2)], 0, CFG)
    assert offsets(at_limit) == {1: 0, 2: F - 1}  # cursor 99 999 = F - r
    assert F - offsets(at_limit)[2] == 1  # the in-frame part is exactly r
    assert at_limit.spill_out_us == C  # 80 001 - 1: exactly the cap
    assert at_limit.deferred == ()
    over = pack_frame(0, [track(1, 99_900, 1), track(2, C + 1, 2)], 0, CFG)
    assert offsets(over) == {1: 0}
    assert reasons(over) == {2: DeferReason.NO_ROOM}  # cursor 100 000 = F - r + 1


def test_a_search_look_before_the_spill_look_may_end_exactly_g_before_the_reserve() -> None:
    """`_place` with the spill look chosen: end + g > F - r. The spill look of 100 000 us has
    r = 20 000; a search look ending at 79 900 (end + g = F - r) is placed, one µs longer is
    `NO_ROOM` (the guard before the spill look is part of the test)."""
    long_look = track(1, F, 2)
    fits = pack_frame(0, [long_look, search(9, 79_900)], 0, CFG)
    assert offsets(fits) == {9: 0, 1: 80_000}  # end 79 900 + g = F - r = 80 000
    assert F - 80_000 == 20_000  # the in-frame part is exactly r
    assert fits.spill_out_us == C
    over = pack_frame(0, [long_look, search(9, 79_901)], 0, CFG)
    assert reasons(over) == {9: DeferReason.NO_ROOM}  # 79 901 + g = F - r + 1
    assert offsets(over) == {1: 20_000}


def test_without_search_a_look_ending_exactly_at_f_is_not_a_spill_look_and_f_plus_1_is() -> None:
    """`_spill_eligible`, no search: u + dwell > F. A look ending at F is not eligible, so the
    boundary guard (rule 6) refuses it; one ending at F + 1 becomes the spill look, spill_out 1."""
    at_boundary = pack_frame(0, [track(1, F)], 0, CFG)
    assert reasons(at_boundary) == {1: DeferReason.NO_ROOM}
    assert at_boundary.placed == ()
    assert at_boundary.spill_out_us == 0
    one_over = pack_frame(0, [track(1, F + 1)], 0, CFG)
    assert offsets(one_over) == {1: 0}
    assert one_over.spill_out_us == 1
