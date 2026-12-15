"""Reconcile / dedupe of element sets (P02 T4): newest epoch per NORAD id wins, losers reasoned."""

from __future__ import annotations

from tests.fixtures.orbits import load_tle

from srs.domain.orbit.elements import OrbitElementSet, tle_checksum
from srs.domain.orbit.reconcile import IgnoredReason, reconcile_newest

EPOCH_FIELD = slice(18, 32)  # line 1 columns 19-32: two-digit year and day of year
INGEST_US = 1_000


def with_epoch(name: str, epoch_text: str, ingested_at_us: int = INGEST_US) -> OrbitElementSet:
    """A golden TLE with another epoch (`YYDDD.DDDDDDDD`), checksum repaired."""
    line1, line2 = load_tle(name)
    body = line1[:18] + epoch_text + line1[32:68]
    return OrbitElementSet.from_lines(
        body + str(tle_checksum(body + "0")), line2, "test", ingested_at_us
    )


def test_the_newest_epoch_of_a_norad_id_wins_and_the_older_is_ignored_with_a_reason() -> None:
    old, mid, new = (
        with_epoch("T5", day) for day in ("26300.00000000", "26305.50000000", "26306.00000000")
    )
    result = reconcile_newest([new, old, mid])
    assert result.kept == (new,)
    assert [(i.orbit, i.reason) for i in result.ignored] == [
        (old, IgnoredReason.OLDER_EPOCH),
        (mid, IgnoredReason.OLDER_EPOCH),
    ]
    assert {i.superseded_by for i in result.ignored} == {new.orbit_id}


def test_an_equal_epoch_duplicate_is_ignored_and_the_later_ingest_wins() -> None:
    first = with_epoch("T5", "26306.00000000", ingested_at_us=10)
    second = with_epoch("T5", "26306.00000000", ingested_at_us=20)
    result = reconcile_newest([first, second])
    assert result.kept == (second,)
    assert [(i.orbit, i.reason) for i in result.ignored] == [(first, IgnoredReason.DUPLICATE_EPOCH)]


def test_the_same_record_twice_keeps_one_and_ignores_one() -> None:
    twin = with_epoch("T5", "26306.00000000")
    result = reconcile_newest([twin, twin])
    assert result.kept == (twin,)
    assert len(result.ignored) == 1
    assert result.ignored[0].reason is IgnoredReason.DUPLICATE_EPOCH


def test_different_satellites_are_all_kept_sorted_by_norad_id() -> None:
    sets = [
        with_epoch(name, "26306.00000000") if name == "T5" else load_set(name)
        for name in ("T5", "T3", "T1")
    ]
    result = reconcile_newest(sets)
    assert [s.norad_id for s in result.kept] == sorted(s.norad_id for s in sets)
    assert result.ignored == ()


def load_set(name: str) -> OrbitElementSet:
    return OrbitElementSet.from_lines(*load_tle(name), source="test", ingested_at_us=INGEST_US)


def test_the_result_does_not_depend_on_the_input_order() -> None:
    sets = [
        with_epoch("T5", day, ingested_at_us=i)
        for i, day in enumerate(
            (
                "26300.00000000",
                "26301.50000000",
                "26301.50000000",
                "26306.00000000",
                "26299.00000000",
            )
        )
    ]
    sets += [load_set("T1"), load_set("T3")]
    expected = reconcile_newest(sets)
    for shift in range(len(sets)):  # every rotation, forwards and backwards
        rotated = sets[shift:] + sets[:shift]
        assert reconcile_newest(rotated) == expected
        assert reconcile_newest(rotated[::-1]) == expected


def test_an_empty_batch_gives_an_empty_result() -> None:
    result = reconcile_newest([])
    assert result.kept == ()
    assert result.ignored == ()
