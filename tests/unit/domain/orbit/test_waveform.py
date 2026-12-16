"""Waveform table and the one dwell function (P04 D1 + D6, N-B1..N-B3, DEC-023)."""

from __future__ import annotations

import pytest
from tests.fixtures.waveforms import DEFAULT_TABLE, GATE_HALF_LENGTH_M

from srs.domain.orbit.errors import (
    GateInBlindRange,
    RangeBeyondTable,
    UnknownWaveform,
    WaveformTableInvalid,
)
from srs.domain.orbit.radar import echo_delay_whole_us
from srs.domain.orbit.waveform import (
    WaveformClass,
    WaveformTable,
    check_gate_start,
    dwell_us,
    largest_dwell_us,
    required_pri_us,
    select_waveform,
    selection_range_m,
    table_from_limits,
    waveform_of,
)

KM = 1000.0


def test_the_top_class_pri_is_the_dec_023_echo_pri_and_ten_pulses_make_133430_us() -> None:
    top = DEFAULT_TABLE.classes[-1]
    assert top.r_max_m == 2020 * KM
    assert top.pri_us == echo_delay_whole_us(2020 * KM) == 13_476
    two_thousand = waveform_of(8, DEFAULT_TABLE)  # the 2000 km class
    assert two_thousand.pri_us == 13_343  # DEC-023: ceil(13342.563808)
    assert dwell_us(8, 10, DEFAULT_TABLE) == 133_430
    assert largest_dwell_us(10, DEFAULT_TABLE) == 134_760


@pytest.mark.parametrize(
    ("r_km", "waveform_id"),
    [(100.0, 1), (250.0, 1), (250.001, 2), (1000.0, 4), (1489.045 + 20.0, 7), (2020.0, 9)],
)
def test_the_smallest_class_that_holds_the_selection_range_is_chosen(
    r_km: float, waveform_id: int
) -> None:
    assert select_waveform(r_km * KM, DEFAULT_TABLE) == waveform_id


def test_selection_uses_the_larger_end_plus_the_gate_so_1489_km_skips_the_1500_km_class() -> None:
    """N-B2: 1489.045 km + the 20 km gate is 1509 km, past a 1500 km class."""
    table = table_from_limits([1_500 * KM, 2_020 * KM], GATE_HALF_LENGTH_M, 0, 0, 0.1)
    r_sel = selection_range_m(900_481.0, 1_489_045.0, table)
    assert r_sel == 1_509_045.0
    assert select_waveform(r_sel, table) == 2  # not the 1500 km class
    assert select_waveform(selection_range_m(900_481.0, 1_400_000.0, table), table) == 1


def test_a_range_beyond_the_top_class_is_a_typed_error_with_both_numbers() -> None:
    with pytest.raises(RangeBeyondTable) as caught:
        select_waveform(2_020_001.0, DEFAULT_TABLE)
    assert caught.value.limit_m == 2_020 * KM


def test_an_unknown_waveform_id_is_a_typed_error() -> None:
    with pytest.raises(UnknownWaveform) as caught:
        dwell_us(99, 10, DEFAULT_TABLE)
    assert caught.value.waveform_id == 99


def test_pulse_width_and_recovery_lengthen_the_pri_and_set_the_blind_range() -> None:
    assert required_pri_us(1_000 * KM, 100, 50) == echo_delay_whole_us(1_000 * KM) + 150
    table = table_from_limits([1_000 * KM], GATE_HALF_LENGTH_M, 100, 50, 0.10)
    entry = table.classes[0]
    assert entry.pri_us == 6_672 + 150
    assert entry.blind_range_m == pytest.approx(299_792_458 * 150e-6 / 2)  # 22.48 km
    assert dwell_us(1, 10, table) == 68_220


def test_a_gate_inside_the_blind_range_is_refused_and_one_outside_is_kept() -> None:
    table = table_from_limits([1_000 * KM], GATE_HALF_LENGTH_M, 100, 50, 0.10)
    with pytest.raises(GateInBlindRange):
        check_gate_start(1, 22_000.0, table)
    check_gate_start(1, 22_500.0, table)
    check_gate_start(1, 0.0, DEFAULT_TABLE)  # tau = t_rec = 0: nothing is eclipsed


def test_a_duty_above_the_limit_is_refused_when_the_table_is_built() -> None:
    with pytest.raises(WaveformTableInvalid, match="exceeds"):
        table_from_limits([1_000 * KM], GATE_HALF_LENGTH_M, 1_000, 0, 0.10)  # 1000 / 7672 > 0.1
    table_from_limits([1_000 * KM], GATE_HALF_LENGTH_M, 600, 0, 0.10)


def test_a_pri_below_the_echo_delay_is_refused() -> None:
    with pytest.raises(WaveformTableInvalid, match="pri_us"):
        WaveformClass(1, 2_000 * KM, 13_342, 0, 0)  # ceil(13342.56) = 13343
    assert WaveformClass(1, 2_000 * KM, 13_343, 0, 0).pri_us == 13_343
    assert WaveformClass(1, 2_000 * KM, 20_000, 0, 0).pri_us == 20_000  # a longer PRI is allowed


@pytest.mark.parametrize(
    "fields",
    [
        {"waveform_id": 0},
        {"waveform_id": 65_536},
        {"r_max_m": 0.0},
        {"r_max_m": float("nan")},
        {"pulse_width_us": -1},
        {"recovery_us": -1},
    ],
)
def test_a_malformed_class_is_refused(fields: dict[str, float]) -> None:
    base = {
        "waveform_id": 1,
        "r_max_m": 1.0e6,
        "pri_us": 9_000,
        "pulse_width_us": 0,
        "recovery_us": 0,
    }
    with pytest.raises(WaveformTableInvalid):
        WaveformClass(**{**base, **fields})  # type: ignore[arg-type]  # keyword dict


def _cls(waveform_id: int, r_km: float) -> WaveformClass:
    return WaveformClass(waveform_id, r_km * KM, 20_000, 0, 0)


@pytest.mark.parametrize(
    ("classes", "gate", "duty"),
    [
        ((), 20_000.0, 0.1),
        ((_cls(1, 500), _cls(1, 600)), 20_000.0, 0.1),  # duplicate id
        ((_cls(1, 600), _cls(2, 500)), 20_000.0, 0.1),  # not rising
        ((_cls(1, 500), _cls(2, 500)), 20_000.0, 0.1),  # not strictly rising
        ((_cls(1, 500),), -1.0, 0.1),
        ((_cls(1, 500),), float("inf"), 0.1),
        ((_cls(1, 500),), 20_000.0, 0.0),
        ((_cls(1, 500),), 20_000.0, 1.5),
    ],
)
def test_a_malformed_table_is_refused(
    classes: tuple[WaveformClass, ...], gate: float, duty: float
) -> None:
    with pytest.raises(WaveformTableInvalid):
        WaveformTable(classes, gate, duty)


def test_dwell_needs_a_positive_pulse_count() -> None:
    with pytest.raises(WaveformTableInvalid, match="n_pulses"):
        dwell_us(1, 0, DEFAULT_TABLE)
