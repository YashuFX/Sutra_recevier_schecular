"""TLE ingest: formats, reject reasons, Alpha-5, epoch, determinism (P02 T1).

Ported from DATS_Samay_Scheduler/backend/tests/unit/domain/test_tle.py and
tests/golden/test_G-04_tle_ingest.py (RULES R1.6). The G-ids are Samay's, not ours, so these are
plain unit tests. The newest-epoch rule moved to reconcile (P02 T4); `accepted` keeps input order.
"""

from __future__ import annotations

import pytest
from tests.fixtures.orbits import load_tle

from srs.domain.errors import InvariantError
from srs.domain.orbit.elements import (
    OrbitElementSet,
    decode_norad,
    norad_of,
    orbit_id_of,
    tle_checksum,
    tle_epoch_us,
)
from srs.domain.orbit.tle import TleRejectReason, check_pair, parse_tle_text

INGESTED_US = 1_793_786_400_000_000
LINE1_28057 = "1 28057U 03049A   06177.78615833  .00000060  00000-0  35940-4 0  1836"
LINE2_28057 = "2 28057  98.4283 247.6961 0000884  88.1964 271.9322 14.35478080140550"


def refresh(body: str) -> str:
    """The same line with a correct checksum in column 69."""
    return body[:68] + str(tle_checksum(body[:68] + "0"))


def ingest(line1: str, line2: str) -> tuple[int, list[TleRejectReason]]:
    batch = parse_tle_text(f"{line1}\n{line2}\n", "test", INGESTED_US)
    return len(batch.accepted), [r.reason for r in batch.rejected]


def test_valid_28057_is_accepted_with_checksums_6_and_0() -> None:
    assert LINE1_28057[-1] == "6"
    assert LINE2_28057[-1] == "0"
    assert ingest(LINE1_28057, LINE2_28057) == (1, [])


def test_checksum_6_changed_to_7_is_rejected() -> None:
    assert ingest(LINE1_28057[:-1] + "7", LINE2_28057) == (0, [TleRejectReason.CHECKSUM])


def test_line_2_with_other_norad_is_rejected_as_mismatch() -> None:
    line2 = refresh("2 28058" + LINE2_28057[7:])
    assert ingest(LINE1_28057, line2) == (0, [TleRejectReason.NORAD_MISMATCH])
    # still a mismatch when the checksum is also wrong: NORAD is checked first
    assert ingest(LINE1_28057, "2 28058" + LINE2_28057[7:])[1] == [TleRejectReason.NORAD_MISMATCH]


def test_alpha5_a0001_is_100001() -> None:
    line1 = refresh("1 A0001" + LINE1_28057[7:])
    line2 = refresh("2 A0001" + LINE2_28057[7:])
    batch = parse_tle_text(f"{line1}\n{line2}\n", "test", INGESTED_US)
    assert [s.norad_id for s in batch.accepted] == [100001]
    assert decode_norad("A0001") == 100001


def test_alpha5_i0001_is_rejected_because_i_and_o_are_not_alpha5_letters() -> None:
    line1 = refresh("1 I0001" + LINE1_28057[7:])
    line2 = refresh("2 I0001" + LINE2_28057[7:])
    assert ingest(line1, line2) == (0, [TleRejectReason.BAD_NORAD])


def test_golden_fixtures_t1_to_t9_all_ingest() -> None:
    text = "".join("\n".join(load_tle(f"T{n}")) + "\n" for n in range(1, 10))
    batch = parse_tle_text(text, "fixtures", INGESTED_US)
    assert len(batch.accepted) == 9
    assert batch.rejected == ()


def test_three_line_format_with_and_without_zero_prefix_name() -> None:
    line1, line2 = load_tle("T3")
    text = f"0 SOME SAT\n{line1}\n{line2}\nPLAIN NAME\n" + "\n".join(load_tle("T4")) + "\n"
    batch = parse_tle_text(text, "x", INGESTED_US)
    assert [s.norad_id for s in batch.accepted] == [28057, 25544]


def test_windows_line_endings_and_blank_lines() -> None:
    line1, line2 = load_tle("T3")
    batch = parse_tle_text(f"\r\n{line1}\r\n{line2}\r\n\r\n", "x", INGESTED_US)
    assert len(batch.accepted) == 1


def test_unpaired_line_1_and_short_line_are_format_rejects() -> None:
    line1, line2 = load_tle("T3")
    unpaired = parse_tle_text(line1 + "\n", "x", INGESTED_US)
    short = parse_tle_text(f"{line1}\n{line2[:60]}\n", "x", INGESTED_US)
    assert [r.reason for r in unpaired.rejected] == [TleRejectReason.FORMAT]
    assert [r.reason for r in short.rejected] == [TleRejectReason.FORMAT]


def test_non_numeric_orbit_field_is_a_format_reject() -> None:
    line1, line2 = load_tle("T3")
    broken = refresh(line2[:8] + "XX.4283" + line2[15:])
    assert check_pair(line1, broken) is TleRejectReason.FORMAT


def test_a_bad_record_never_stops_the_batch_and_order_is_kept() -> None:
    t3, t1 = load_tle("T3"), load_tle("T1")
    text = "\n".join((*t3, t1[0][:-1] + "0", t1[1], *t1)) + "\n"
    batch = parse_tle_text(text, "x", INGESTED_US)
    assert [s.norad_id for s in batch.accepted] == [28057, 5]
    assert [r.reason for r in batch.rejected] == [TleRejectReason.CHECKSUM]
    assert batch == parse_tle_text(text, "x", INGESTED_US)


def test_decode_norad_edges() -> None:
    assert decode_norad("28057") == 28057
    assert decode_norad("  123") == 123
    assert decode_norad("Z9999") == 339_999
    assert decode_norad("J0000") == 180_000  # I is skipped: H=17, J=18
    for bad in ("O0001", "a0001", "A00x1", "1234", "123456", "12a45"):
        with pytest.raises(ValueError, match="NORAD"):
            decode_norad(bad)


def with_epoch_day(day_field: str) -> tuple[str, str]:
    line1, line2 = load_tle("T3")
    return refresh(line1[:20] + day_field + line1[32:]), line2


@pytest.mark.parametrize("day_field", ["999.00000000", "  0.50000000", "367.00000000"])
def test_epoch_day_outside_1_to_366_is_a_format_reject_and_never_ingested(day_field: str) -> None:
    line1, line2 = with_epoch_day(day_field)
    assert check_pair(line1, line2) is TleRejectReason.FORMAT  # the checksum is valid
    batch = parse_tle_text(f"{line1}\n{line2}\n", "x", INGESTED_US)
    assert batch.accepted == ()
    assert [r.reason for r in batch.rejected] == [TleRejectReason.FORMAT]


@pytest.mark.parametrize("day_field", ["  1.00000000", "366.99999999"])
def test_epoch_day_limits_are_inclusive(day_field: str) -> None:
    assert check_pair(*with_epoch_day(day_field)) is None


def test_mean_motion_zero_is_a_format_reject() -> None:
    line1, line2 = load_tle("T3")
    zero = refresh(line2[:52] + " 0.00000000" + line2[63:])
    assert check_pair(line1, zero) is TleRejectReason.FORMAT
    assert parse_tle_text(f"{line1}\n{zero}\n", "x", INGESTED_US).accepted == ()


def test_epoch_in_integer_microseconds_and_two_digit_year_pivot() -> None:
    line1, _ = load_tle("T5")  # 26306.00000000 = 2026-11-02T00:00:00Z (day 306)
    assert tle_epoch_us(line1) == 1_793_577_600_000_000
    assert (
        tle_epoch_us("1 00005U 58002B   57001.50000000" + " " * 37) == -410_184_000_000_000
    )  # 1957-01-01 12:00 UTC: 57 is 19xx
    assert tle_epoch_us("1 00005U 58002B   56001.00000000" + " " * 37) > 0  # 56 is 20xx


def test_element_set_is_frozen_hashable_and_identified_by_its_lines() -> None:
    line1, line2 = load_tle("T3")
    orbit = OrbitElementSet.from_lines(line1 + "  ", line2, "src", INGESTED_US)
    assert orbit.norad_id == norad_of(line1) == 28057
    assert orbit.orbit_id == orbit_id_of(line1, line2)
    assert len(orbit.orbit_id) == 64
    assert orbit.source == "src"
    assert hash(orbit) == hash(OrbitElementSet.from_lines(line1, line2, "src", INGESTED_US))


@pytest.mark.parametrize(
    ("field", "value"),
    [("norad_id", 1), ("orbit_id", "0" * 64), ("epoch_us", 0), ("line2", "2 28058" + "0" * 63)],
)
def test_direct_construction_rechecks_every_derived_field(field: str, value: object) -> None:
    line1, line2 = load_tle("T3")
    good = OrbitElementSet.from_lines(line1, line2, "src", INGESTED_US)
    fields = {name: getattr(good, name) for name in good.__dataclass_fields__}
    fields[field] = value
    with pytest.raises(InvariantError) as raised:
        OrbitElementSet(**fields)
    assert raised.value.field in {field, "line2"}


def test_unparseable_line_1_is_an_invariant_error_on_the_field() -> None:
    line1, line2 = load_tle("T3")
    with pytest.raises(InvariantError) as raised:
        OrbitElementSet.from_lines("1 ZZZZZU" + line1[8:], line2, "src", INGESTED_US)
    assert raised.value.field == "line1"


def test_a_wrong_line_mark_and_a_wrong_length_are_format_rejects() -> None:
    line1, line2 = load_tle("T3")
    assert check_pair(line1, "3 " + line2[2:]) is TleRejectReason.FORMAT
    assert check_pair(line1 + " ", line2) is TleRejectReason.FORMAT
    assert check_pair(line1[:-1] + "x", line2) is TleRejectReason.FORMAT


def test_an_unparseable_epoch_or_mean_motion_field_is_a_format_reject() -> None:
    line1, line2 = load_tle("T3")
    assert check_pair(refresh(line1[:20] + "xxx.xxxxxxxx" + line1[32:]), line2) is (
        TleRejectReason.FORMAT
    )


def test_a_record_that_passes_the_pair_check_but_not_the_set_is_a_format_reject() -> None:
    # check_pair does not read the epoch year, but from_lines must parse it: the batch records
    # FORMAT for the record and goes on.
    line1, line2 = load_tle("T3")
    broken = refresh(line1[:18] + "xx" + line1[20:])
    assert check_pair(broken, line2) is None
    batch = parse_tle_text(f"{broken}\n{line2}\n", "x", INGESTED_US)
    assert batch.accepted == ()
    assert [r.reason for r in batch.rejected] == [TleRejectReason.FORMAT]
