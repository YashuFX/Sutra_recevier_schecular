"""Tier 2 values and the aging rank (P04 T1; DEC-027 rank-only promotion)."""

from __future__ import annotations

import pytest

from srs.domain.errors import InvariantError
from srs.domain.tier2.model import LookClass, LookDemand, PlacedLook, promoted_class


@pytest.mark.parametrize(
    ("cls", "age", "expected"),
    [
        (LookClass.SEARCH, 0, LookClass.SEARCH),
        (LookClass.SEARCH, 2, LookClass.SEARCH),
        (LookClass.SEARCH, 3, LookClass.CUED),  # T2-03: deferred 3 frames -> ranked cued
        (LookClass.SEARCH, 6, LookClass.TRACK),
        (LookClass.SEARCH, 9, LookClass.TRACK),  # never to confirm
        (LookClass.SEARCH, 300, LookClass.TRACK),
        (LookClass.CUED, 3, LookClass.TRACK),
        (LookClass.TRACK, 30, LookClass.TRACK),
        (LookClass.CONFIRM, 30, LookClass.CONFIRM),  # confirm keeps its rank (DEC-027)
    ],
)
def test_promotion_walks_search_cued_track_and_never_reaches_confirm(
    cls: LookClass, age: int, expected: LookClass
) -> None:
    assert promoted_class(cls, age, 3) == expected


def test_the_class_order_is_confirm_track_cued_search() -> None:
    assert sorted(LookClass, reverse=True) == [
        LookClass.SEARCH,
        LookClass.CUED,
        LookClass.TRACK,
        LookClass.CONFIRM,
    ]


@pytest.mark.parametrize("change", [{"dwell_us": 0}, {"dwell_us": -5}, {"n_rx": -1}, {"age": -1}])
def test_a_malformed_demand_is_refused(change: dict[str, int]) -> None:
    fields = {"look_id": 1, "task_id": 1, "cls": LookClass.TRACK, "dwell_us": 1, "n_rx": 1}
    with pytest.raises(InvariantError):
        LookDemand(deadline_frame=None, **{**fields, **change})  # type: ignore[arg-type]


def test_a_placed_look_knows_where_it_ends() -> None:
    look = PlacedLook(1, 1, LookClass.TRACK, offset_us=60_100, dwell_us=60_000, n_rx=7)
    assert look.end_us == 120_100
