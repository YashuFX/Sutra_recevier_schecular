"""Search-look sizing and the gate invariants (P05 D3, D14; Physics PC-P2, recomputed).

The table is the default one (250 km steps to 2000 km plus 2020 km, tau = t_rec = 0): PRI of the
1250 km class 8 340 us, of 1500 km 10 007 us, of 2020 km 13 476 us, of 1000 km 6 672 us.
"""

from __future__ import annotations

import math

import pytest
from tests.fixtures.waveforms import DEFAULT_TABLE

from srs.core.settings import Settings
from srs.domain.errors import InvariantError
from srs.domain.orbit import search
from srs.domain.orbit.errors import (
    GateBeyondClass,
    GateInBlindRange,
    RangeBeyondTable,
)
from srs.domain.orbit.search import (
    SearchConfig,
    SearchLook,
    SearchRefusal,
    search_gate_m,
    search_look,
)
from srs.domain.orbit.waveform import (
    WaveformClass,
    WaveformTable,
    check_gate,
    check_gate_end,
    select_waveform,
    selection_range_m,
    waveform_of,
)

KM = 1000.0
FRAME_US, GUARD_US, SHARE_LEFT_US = 100_000, 100, 19_800  # F, g, F - 2 g - C (C = 80 000)
CFG = SearchConfig(FRAME_US, GUARD_US, search_pulses=10, search_min_pulses=1)
MANY = SearchConfig(FRAME_US, GUARD_US, search_pulses=30, search_min_pulses=1)


def test_2020_km_holds_at_most_7_pulses_in_99900_us() -> None:
    look = search_look(2_020 * KM, DEFAULT_TABLE, MANY)
    assert isinstance(look, SearchLook)
    assert (look.waveform_id, look.n_pulses, look.dwell_us) == (9, 7, 7 * 13_476)
    assert look.dwell_us == 94_332 <= CFG.max_dwell_us == 99_900


def test_1000_km_holds_14_pulses() -> None:
    look = search_look(1_000 * KM, DEFAULT_TABLE, MANY)
    assert isinstance(look, SearchLook)
    assert (look.n_pulses, look.dwell_us) == (14, 14 * 6_672)


def test_the_configured_pulse_count_caps_what_fits() -> None:
    look = search_look(2_020 * KM, DEFAULT_TABLE, CFG)  # 10 configured, 7 fit
    assert isinstance(look, SearchLook)
    assert look.n_pulses == 7
    look = search_look(250 * KM, DEFAULT_TABLE, CFG)  # PRI 1 669: 59 fit, 10 configured
    assert isinstance(look, SearchLook)
    assert look.n_pulses == 10


@pytest.mark.parametrize(("r_far_km", "pulses"), [(2_020, 1), (1_000, 2), (500, 5)])
def test_beside_a_full_non_search_share_19800_us_fit_1_2_5_pulses(
    r_far_km: int, pulses: int
) -> None:
    look = search_look(r_far_km * KM, DEFAULT_TABLE, MANY, budget_us=SHARE_LEFT_US)
    assert isinstance(look, SearchLook)
    assert look.n_pulses == pulses


def test_just_below_a_class_edge_the_far_edge_picks_that_class_not_the_next() -> None:
    """D14 / PC-P2a: 1 240 km far edge -> the 1250 km class (PRI 8 340, 11 pulses in 99 900 us)."""
    look = search_look(1_240 * KM, DEFAULT_TABLE, MANY)
    assert isinstance(look, SearchLook)
    assert waveform_of(look.waveform_id, DEFAULT_TABLE).r_max_m == 1_250 * KM
    assert (look.waveform_id, look.n_pulses, look.dwell_us) == (5, 11, 11 * 8_340)
    assert 99_900 // 8_340 == 11


def _the_far_edge_assertions(far_edge_m: float) -> None:
    """What the D14 test asserts; the mutant below must fail it."""
    look = search_look(far_edge_m, DEFAULT_TABLE, MANY)
    assert isinstance(look, SearchLook)
    assert (look.waveform_id, look.n_pulses) == (5, 11)


def _double_counting(r_far_m: float, table: WaveformTable) -> int:
    """The mutant: the half-length is added a second time (`selection_range_m`)."""
    return select_waveform(selection_range_m(r_far_m, r_far_m, table), table)


def test_the_double_counting_mutant_picks_the_1500_km_class_and_fails_the_test(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    far_edge_m = 1_240 * KM
    wrong_id = _double_counting(far_edge_m, DEFAULT_TABLE)
    assert waveform_of(wrong_id, DEFAULT_TABLE).pri_us == 10_007  # 9 pulses in 99 900 us
    assert 99_900 // 10_007 == 9
    _the_far_edge_assertions(far_edge_m)  # the product passes
    monkeypatch.setattr(search, "select_waveform", _double_counting)
    with pytest.raises(AssertionError):
        _the_far_edge_assertions(far_edge_m)  # the mutant does not


def test_the_far_edge_at_a_class_limit_stays_in_that_class() -> None:
    look = search_look(1_250 * KM, DEFAULT_TABLE, MANY)
    assert isinstance(look, SearchLook)
    assert look.waveform_id == 5


def test_a_search_look_that_cannot_reach_the_minimum_is_refused_with_a_reason() -> None:
    slow = WaveformTable(
        (WaveformClass(1, 2_000 * KM, 13_476, 0, 0),), gate_half_length_m=20_000.0, max_duty=0.1
    )
    assert search_look(1_500 * KM, slow, CFG) == SearchLook(1, 7, 7 * 13_476)
    eight = SearchConfig(FRAME_US, GUARD_US, search_pulses=10, search_min_pulses=8)
    assert search_look(1_500 * KM, slow, eight) is SearchRefusal.SEARCH_DWELL_TOO_LONG
    huge_pri = WaveformTable(
        (WaveformClass(1, 2_000 * KM, 120_000, 0, 0),), gate_half_length_m=0.0, max_duty=0.1
    )
    assert search_look(1_500 * KM, huge_pri, CFG) is SearchRefusal.SEARCH_DWELL_TOO_LONG
    assert SearchRefusal.SEARCH_DWELL_TOO_LONG.value == "SEARCH_DWELL_TOO_LONG"


def test_a_range_beyond_the_table_is_the_typed_table_error() -> None:
    with pytest.raises(RangeBeyondTable):
        search_look(2_021 * KM, DEFAULT_TABLE, CFG)


@pytest.mark.parametrize("bad", [0.0, -1.0, math.nan, math.inf])
def test_a_far_edge_that_is_not_a_positive_number_is_refused(bad: float) -> None:
    with pytest.raises(InvariantError):
        search_look(bad, DEFAULT_TABLE, CFG)


def test_every_far_edge_gives_a_dwell_that_pack_frame_accepts() -> None:
    """Over the whole table: dwell <= F - g (DEC-026 rule 7), so no frame is ever refused."""
    for far_m in range(50_000, 2_020_001, 10_000):
        look = search_look(float(far_m), DEFAULT_TABLE, CFG)
        assert isinstance(look, SearchLook)
        assert 0 < look.dwell_us <= CFG.max_dwell_us
        assert look.n_pulses <= CFG.search_pulses
        assert waveform_of(look.waveform_id, DEFAULT_TABLE).r_max_m >= far_m


def test_search_gate_is_the_raster_extent_widened_outward() -> None:
    assert search_gate_m(700_000.4, 1_239_999.2, 5, DEFAULT_TABLE) == (700_000, 1_240_000)
    assert search_gate_m(0.0, 1_250 * KM, 5, DEFAULT_TABLE) == (0, 1_250_000)


def test_search_gate_end_beyond_the_class_is_a_typed_error() -> None:
    with pytest.raises(GateBeyondClass) as raised:
        search_gate_m(700_000.0, 1_250_000.5, 5, DEFAULT_TABLE)  # ceil -> 1 250 001 m
    assert raised.value.class_r_max_m == 1_250_000.0


def test_search_gate_inside_the_blind_range_is_a_typed_error() -> None:
    blind = WaveformTable(
        (WaveformClass(1, 500 * KM, 3_536, 100, 100),), gate_half_length_m=20_000.0, max_duty=0.1
    )
    assert waveform_of(1, blind).blind_range_m == pytest.approx(29_979.2458)
    with pytest.raises(GateInBlindRange):
        search_gate_m(10_000.0, 400_000.0, 1, blind)
    assert search_gate_m(30_000.0, 400_000.0, 1, blind) == (30_000, 400_000)


def test_search_gate_refuses_an_inverted_extent() -> None:
    with pytest.raises(InvariantError):
        search_gate_m(900_000.0, 800_000.0, 5, DEFAULT_TABLE)


def test_the_gate_end_check_is_inclusive_at_the_class_limit() -> None:
    check_gate_end(4, 1_000_000.0, DEFAULT_TABLE)
    with pytest.raises(GateBeyondClass):
        check_gate_end(4, 1_000_001.0, DEFAULT_TABLE)
    check_gate(4, 845_000.0, 885_000.0, DEFAULT_TABLE)


def test_search_config_validates_and_comes_from_settings() -> None:
    with pytest.raises(InvariantError):
        SearchConfig(FRAME_US, FRAME_US, 10, 1)
    with pytest.raises(InvariantError):
        SearchConfig(FRAME_US, GUARD_US, 10, 0)
    with pytest.raises(InvariantError):
        SearchConfig(FRAME_US, GUARD_US, 2, 3)
    cfg = Settings.model_validate({"db_user": "t", "db_password": "t"}).search_config()
    assert cfg == CFG


def test_the_search_pulse_counts_come_from_the_srs_search_keys(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    for key, value in {
        "SRS_DB_USER": "t",
        "SRS_DB_PASSWORD": "t",
        "SRS_SEARCH_PULSES": "7",
        "SRS_SEARCH_MIN_PULSES": "2",
    }.items():
        monkeypatch.setenv(key, value)
    cfg = Settings().search_config()
    assert (cfg.search_pulses, cfg.search_min_pulses) == (7, 2)
    monkeypatch.setenv("SRS_SEARCH_PULSES", "1")  # below the minimum: refused at start-up
    with pytest.raises(InvariantError):
        Settings().search_config()
