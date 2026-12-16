"""`compile_frame`: pointing, gate, rx, identities, refusals and the input contract (P05 T1).

Targets are `LinearSky` fakes behind the `Propagator` port (D10): the compiler never imports the
SGP4 adapter. Goldens CMP-01..03 are in `tests/golden/`; the mutation tests in `test_mutations.py`.
"""

from __future__ import annotations

from dataclasses import replace

import pytest
from tests.fixtures.compiling import (
    FRAME_K,
    T_FRAME_US,
    default_config,
    one_look,
    pack_of,
    placed,
    sky_at,
    spec_of,
    t2_config,
)
from tests.golden.tier2_fixture import GT_T2_CONFIG

from srs.domain.compiler.compile import compile_frame
from srs.domain.compiler.config import CompilerConfig
from srs.domain.compiler.errors import CompileInputInvalid, LookOrderOverflow, LookRefused
from srs.domain.icd.errors import IcdFieldOutOfRange
from srs.domain.icd.messages import PlanLook
from srs.domain.orbit.look_check import LookRefusal
from srs.domain.orbit.waveform import WaveformClass, WaveformTable
from srs.domain.tier2.model import LookClass, LookDemand
from srs.domain.tier2.pack import pack_frame

EXPERIMENT = 42
KM = 1000.0


def compile_one(
    sky_kw: dict[str, float] | None = None,
    cfg: CompilerConfig | None = None,
    n_rx: int = 1,
    cls: LookClass = LookClass.TRACK,
    task_id: int = 77,
) -> PlanLook:
    cfg = cfg or default_config()
    pack, specs = one_look(cfg, sky_at(**(sky_kw or {})), n_rx=n_rx)
    (look,) = pack.placed
    pack = pack_of(replace(look, cls=cls, task_id=task_id))
    return compile_frame(EXPERIMENT, FRAME_K, T_FRAME_US, pack, specs, cfg).body.looks[0]


def test_a_look_compiles_to_its_pointing_gate_class_and_ids() -> None:
    cfg = default_config()
    wire = compile_one({"az_deg": 30.0, "el_deg": 45.0, "range_m": 865_000.0})
    assert (wire.tx_az_mdeg, wire.tx_el_mdeg) == (30_000, 45_000)
    assert (wire.gate_start_m, wire.gate_end_m) == (845_000, 885_000)
    assert wire.class_id == cfg.class_bytes[LookClass.TRACK] == 1
    assert wire.task_id == 77
    assert wire.look_id == FRAME_K * 256 + 0
    assert wire.t_start_us == T_FRAME_US
    assert wire.waveform_id == 4  # 865 + 20 = 885 km: the 1000 km class of the default table
    assert wire.dwell_us == 10 * 6_672  # n_pulses x PRI of that class, never recomputed
    assert wire.n_rx == 1


def test_the_plan_carries_the_experiment_frame_and_t_frame() -> None:
    cfg = default_config()
    pack, specs = one_look(cfg)
    plan = compile_frame(EXPERIMENT, FRAME_K, T_FRAME_US, pack, specs, cfg)
    assert (plan.body.experiment_id, plan.body.frame_id, plan.body.t_frame_us) == (
        EXPERIMENT,
        FRAME_K,
        T_FRAME_US,
    )
    assert plan.body.flags == 0  # DEC-029 rule 5: DEGRADED never reaches the board


def test_pointing_is_the_whole_dwell_mid_instant() -> None:
    """A target moving 0.8 deg/s: the look points where it is half a dwell after the start."""
    wire = compile_one({"az_rate_dps": 0.8, "el_rate_dps": 0.0})
    mid_s = wire.dwell_us // 2 / 1e6
    assert wire.tx_az_mdeg == round((30.0 + 0.8 * mid_s) * 1000)
    assert wire.tx_az_mdeg != 30_000


def test_the_spill_look_compiles_into_its_own_frame_with_the_whole_dwell_mid() -> None:
    """D2, DEC-026 worked case: start +20 100 us, dwell 133 430 us, ending past the frame."""
    cfg = default_config()
    classes = (
        WaveformClass(1, 740_000.0, 5_000, 0, 0),
        WaveformClass(2, 2_000_000.0, 13_343, 0, 0),
    )
    cfg = replace(cfg, waveforms=WaveformTable(classes, 20_000.0, 0.10))
    demands = [
        LookDemand(1, 1, LookClass.SEARCH, 20_000, None, 1),
        LookDemand(2, 2, LookClass.TRACK, 133_430, FRAME_K + 5, 1),
    ]
    pack = pack_frame(FRAME_K, demands, 0, GT_T2_CONFIG)
    sky = sky_at(range_m=600 * KM, az_rate_dps=1.0)
    specs = {1: spec_of(sky, 1, 4), 2: spec_of(sky_at(range_m=1_900 * KM, az_rate_dps=1.0), 2, 10)}
    plan = compile_frame(EXPERIMENT, FRAME_K, T_FRAME_US, pack, specs, cfg)
    search, spill = plan.body.looks
    assert (spill.t_start_us, spill.dwell_us) == (T_FRAME_US + 20_100, 133_430)
    assert spill.t_start_us + spill.dwell_us > T_FRAME_US + 100_000  # past the end of its frame
    assert spill.tx_az_mdeg == round((30.0 + 20_100 / 1e6 + 133_430 // 2 / 1e6) * 1000)
    assert (search.class_id, search.task_id) == (3, 0)  # a search look has no task
    assert (search.look_id, spill.look_id) == (FRAME_K * 256, FRAME_K * 256 + 1)  # spill last


def test_wire_look_ids_differ_from_the_demand_ids_and_the_map_is_carried() -> None:
    cfg = t2_config()
    sky = sky_at(range_m=600 * KM)
    pack = pack_of(placed(901, 0, 10_000), placed(37, 10_100, 20_000), placed(5, 30_200, 5_000))
    specs = {901: spec_of(sky, 1, 2), 37: spec_of(sky, 1, 4), 5: spec_of(sky, 1, 1)}
    plan = compile_frame(EXPERIMENT, FRAME_K, T_FRAME_US, pack, specs, cfg)
    base = FRAME_K * 256
    assert plan.id_map == ((901, base), (37, base + 1), (5, base + 2))
    assert plan.look_id_of(37) == base + 1
    assert plan.look_id_of(999) is None


def test_a_demand_deferred_to_a_later_frame_gets_that_frames_id() -> None:
    cfg = t2_config()
    sky = sky_at(range_m=600 * KM)
    specs = {1: spec_of(sky, 1, 2)}
    early = compile_frame(
        EXPERIMENT, FRAME_K, T_FRAME_US, pack_of(placed(1, 0, 10_000)), specs, cfg
    )
    later_pack = pack_of(placed(1, 0, 10_000), frame_k=FRAME_K + 3)
    later = compile_frame(EXPERIMENT, FRAME_K + 3, T_FRAME_US + 300_000, later_pack, specs, cfg)
    early_id, later_id = early.look_id_of(1), later.look_id_of(1)
    assert early_id is not None
    assert later_id == early_id + 3 * 256


def test_the_class_byte_is_the_original_class_not_the_promoted_one() -> None:
    """DEC-028 rule 3: an aged search look (ranked as cued) compiles as SEARCH; the table maps."""
    cfg = t2_config()
    demands = [
        LookDemand(1, 1, LookClass.TRACK, 10_000, FRAME_K + 5, 1),
        LookDemand(2, 2, LookClass.SEARCH, 20_000, None, 1, age=3),  # promoted to cued for rank
    ]
    pack = pack_frame(FRAME_K, demands, 0, GT_T2_CONFIG)
    sky = sky_at(range_m=600 * KM)
    specs = {1: spec_of(sky, 1, 2), 2: spec_of(sky, 1, 4)}
    plan = compile_frame(EXPERIMENT, FRAME_K, T_FRAME_US, pack, specs, cfg)
    assert [look.class_id for look in plan.body.looks] == [1, 3]
    renumbered = replace(
        cfg,
        class_bytes={
            LookClass.CONFIRM: 9,
            LookClass.TRACK: 8,
            LookClass.CUED: 7,
            LookClass.SEARCH: 6,
        },
    )
    other = compile_frame(EXPERIMENT, FRAME_K, T_FRAME_US, pack, specs, renumbered)
    assert [look.class_id for look in other.body.looks] == [8, 6]
    stripped = [replace(look, class_id=0) for look in plan.body.looks]
    assert stripped == [replace(look, class_id=0) for look in other.body.looks]  # only the byte


def test_a_missing_spec_names_the_demand_and_nothing_is_half_compiled() -> None:
    cfg = t2_config()
    sky = sky_at(range_m=600 * KM)
    pack = pack_of(placed(1, 0, 10_000), placed(2, 10_100, 10_000))
    with pytest.raises(CompileInputInvalid) as raised:
        compile_frame(EXPERIMENT, FRAME_K, T_FRAME_US, pack, {1: spec_of(sky, 1, 2)}, cfg)
    assert raised.value.demand_id == 2


def test_a_look_outside_the_fence_at_mid_dwell_is_refused_naming_the_demand() -> None:
    cfg = default_config()
    pack, specs = one_look(cfg, sky_at(az_deg=150.0))  # the fence is +-60 deg about north
    with pytest.raises(LookRefused) as raised:
        compile_frame(EXPERIMENT, FRAME_K, T_FRAME_US, pack, specs, cfg)
    assert (raised.value.demand_id, raised.value.refusal) == (7, LookRefusal.OUT_OF_FENCE)


def test_a_look_that_leaves_its_class_window_is_refused() -> None:
    cfg = default_config()
    pack, specs = one_look(cfg, sky_at(range_m=865_000.0, range_rate_mps=3_000_000.0))
    with pytest.raises(LookRefused) as raised:
        compile_frame(EXPERIMENT, FRAME_K, T_FRAME_US, pack, specs, cfg)
    assert raised.value.refusal is LookRefusal.CLASS_WINDOW


def test_the_dwell_must_be_n_pulses_times_the_class_pri() -> None:
    cfg = default_config()
    pack, specs = one_look(cfg)
    bad = pack_of(replace(pack.placed[0], dwell_us=pack.placed[0].dwell_us + 1))
    with pytest.raises(CompileInputInvalid) as raised:
        compile_frame(EXPERIMENT, FRAME_K, T_FRAME_US, bad, specs, cfg)
    assert (raised.value.demand_id, raised.value.field) == (7, "dwell_us")


def test_a_frame_id_that_is_not_the_packs_is_refused() -> None:
    cfg = default_config()
    pack, specs = one_look(cfg)
    with pytest.raises(CompileInputInvalid) as raised:
        compile_frame(EXPERIMENT, FRAME_K + 1, T_FRAME_US, pack, specs, cfg)
    assert raised.value.demand_id is None


@pytest.mark.parametrize("n_rx", [0, 8])
def test_n_rx_must_be_1_to_7(n_rx: int) -> None:
    cfg = default_config()
    pack, specs = one_look(cfg)
    bad = pack_of(replace(pack.placed[0], n_rx=n_rx))
    with pytest.raises(CompileInputInvalid) as raised:
        compile_frame(EXPERIMENT, FRAME_K, T_FRAME_US, bad, specs, cfg)
    assert (raised.value.demand_id, raised.value.field) == (7, "n_rx")


def test_a_negative_task_id_is_a_typed_error_naming_the_demand() -> None:
    with pytest.raises(CompileInputInvalid) as raised:
        compile_one(task_id=-5)
    assert (raised.value.demand_id, raised.value.field) == (7, "task_id")


def test_a_63_bit_task_id_compiles_to_its_low_32_bits() -> None:
    task_id = (0x1234_5678 << 32) | 0x9ABC_DEF0
    assert compile_one(task_id=task_id).task_id == 0x9ABC_DEF0


def test_a_frame_of_257_one_rx_looks_is_a_typed_order_error_not_a_colliding_id() -> None:
    """DEC-029 rule 4, bypassing the start-up check: order 256 would equal order 0 of frame + 1."""
    cfg = t2_config()
    sky = sky_at(range_m=600 * KM)
    looks = tuple(placed(i + 1, 100 * i, 5_000) for i in range(257))
    specs = {i + 1: spec_of(sky, 1, 1) for i in range(257)}
    with pytest.raises(LookOrderOverflow) as raised:
        compile_frame(EXPERIMENT, FRAME_K, T_FRAME_US, pack_of(*looks), specs, cfg)
    assert raised.value.order == 256


def test_256_looks_get_distinct_ids_but_do_not_fit_the_u8_look_count() -> None:
    """Order 255 is the last valid order; n_looks is a u8, so the 256th look fails in the packer."""
    cfg = t2_config()
    sky = sky_at(range_m=600 * KM)
    looks = tuple(placed(i + 1, 100 * i, 5_000) for i in range(256))
    specs = {i + 1: spec_of(sky, 1, 1) for i in range(256)}
    with pytest.raises(IcdFieldOutOfRange) as raised:
        compile_frame(EXPERIMENT, FRAME_K, T_FRAME_US, pack_of(*looks), specs, cfg)
    assert raised.value.field == "n_looks"
    plan = compile_frame(EXPERIMENT, FRAME_K, T_FRAME_US, pack_of(*looks[:255]), specs, cfg)
    assert len({look.look_id for look in plan.body.looks}) == 255


def test_look_id_zero_compiles_and_is_valid() -> None:
    cfg = t2_config()
    pack = pack_of(placed(1, 0, 5_000), frame_k=0)
    plan = compile_frame(
        EXPERIMENT, 0, T_FRAME_US, pack, {1: spec_of(sky_at(range_m=600 * KM), 1, 1)}, cfg
    )
    assert plan.body.looks[0].look_id == 0
    assert plan.look_id_of(1) == 0


def test_an_empty_pack_compiles_to_an_empty_plan() -> None:
    plan = compile_frame(EXPERIMENT, FRAME_K, T_FRAME_US, pack_of(), {}, default_config())
    assert plan.body.looks == ()
    assert plan.id_map == ()


def test_the_cue_evaluation_is_per_look_metadata_and_flags_a_stale_tle() -> None:
    cfg = default_config()  # the fixture TLE is years old: STALE_TLE and a wide box
    pack, specs = one_look(cfg)
    plan = compile_frame(EXPERIMENT, FRAME_K, T_FRAME_US, pack, specs, cfg)
    (look,) = plan.looks
    assert look.demand_id == 7
    assert look.cue.degraded
    assert "STALE_TLE" in look.cue.explanation
