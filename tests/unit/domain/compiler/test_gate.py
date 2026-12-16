"""The compiled gate: class invariants and the GATE_TOO_SHORT metadata (P05 D4, D14, D15).

A top-class look (2000 km target, gate +-20 km, PRI 13 476 us, 10 pulses = 134 760 us) closing at
7 km/s: the range walks 471.7 m either side of the mid-dwell range, the gate stays centred on it.
"""

from __future__ import annotations

import math
from dataclasses import replace

import pytest
from tests.fixtures.compiling import (
    FRAME_K,
    T_FRAME_US,
    default_config,
    one_look,
    sky_at,
)

from srs.domain.compiler.compile import compile_frame
from srs.domain.compiler.config import CompilerConfig
from srs.domain.compiler.errors import CompileInputInvalid
from srs.domain.compiler.plan import FramePlan
from srs.domain.orbit.beam import BeamConfig
from srs.domain.orbit.cue import CueModel, DegradedReason
from srs.domain.orbit.waveform import table_from_limits

EXPERIMENT = 42
RHO_DOT = -7_000.0  # closing: range_rate is positive when the range grows
R_START_M = 2_000_000.0
DWELL_US = 134_760
H_M = 20_000.0


def _plan(cfg: CompilerConfig, range_m: float = R_START_M, **sky: float) -> FramePlan:
    pack, specs = one_look(cfg, sky_at(range_m=range_m, **sky))
    return compile_frame(EXPERIMENT, FRAME_K, T_FRAME_US, pack, specs, cfg)


def _with_sigma(sigma_m: float, cfg: CompilerConfig | None = None) -> CompilerConfig:
    return replace(cfg or default_config(), cue_model=CueModel(3.0, sigma_m, 0.0))


def test_the_top_class_look_has_the_134760_us_dwell_the_numbers_assume() -> None:
    (look,) = _plan(default_config(), range_rate_mps=RHO_DOT).body.looks
    assert (look.waveform_id, look.dwell_us) == (9, DWELL_US)


def test_sigma_6500_is_not_degraded_and_6520_is_gate_too_short_at_7_km_per_s() -> None:
    ok = _plan(_with_sigma(6_500.0), range_rate_mps=RHO_DOT).looks[0].cue
    assert ok.reasons == ()
    assert not ok.degraded
    short = _plan(_with_sigma(6_520.0), range_rate_mps=RHO_DOT).looks[0].cue
    assert short.reasons == (DegradedReason.GATE_TOO_SHORT,)
    assert short.explanation == "GATE_TOO_SHORT"


def test_the_walk_term_uses_the_mid_dwell_range_rate_not_a_constant() -> None:
    """Same sigma 6 520 m: closing or opening trips it; a target at rest does not (19 560 < h)."""
    for rate, start_m in ((RHO_DOT, R_START_M), (-RHO_DOT, 1_990_000.0)):  # stay inside 2 000 km
        cue = _plan(_with_sigma(6_520.0), start_m, range_rate_mps=rate).looks[0].cue
        assert cue.reasons == (DegradedReason.GATE_TOO_SHORT,)
    assert _plan(_with_sigma(6_520.0)).looks[0].cue.reasons == ()


def test_the_gate_stays_centred_on_the_mid_dwell_range_and_is_not_widened_by_the_walk() -> None:
    (look,) = _plan(_with_sigma(6_500.0), range_rate_mps=RHO_DOT).body.looks
    r_mid_m = R_START_M + RHO_DOT * (DWELL_US / 2 / 1_000_000)
    assert (look.gate_start_m, look.gate_end_m) == (
        math.floor(r_mid_m - H_M),
        math.ceil(r_mid_m + H_M),
    )
    assert look.gate_end_m - look.gate_start_m in (2 * int(H_M), 2 * int(H_M) + 1)


def test_the_gate_too_short_flag_is_metadata_outside_the_digest() -> None:
    fine = _plan(_with_sigma(6_500.0), range_rate_mps=RHO_DOT)
    short = _plan(_with_sigma(6_520.0), range_rate_mps=RHO_DOT)
    assert fine.looks[0].cue != short.looks[0].cue
    assert fine.body == short.body
    assert fine.sha256 == short.sha256
    assert short.body.flags == 0  # DEGRADED never reaches the board


def test_cmp_03_is_unchanged_a_still_target_at_865_km_has_no_walk_term() -> None:
    plan = _plan(_with_sigma(6_500.0), range_m=865_000.0)
    assert (plan.body.looks[0].gate_start_m, plan.body.looks[0].gate_end_m) == (845_000, 885_000)
    assert plan.looks[0].cue.reasons == ()


@pytest.mark.parametrize("bw_deg", [3.0, 5.0])
def test_a_spec_gate_past_the_class_window_is_a_typed_error_naming_the_demand(
    bw_deg: float,
) -> None:
    """975 km + the table's 20 km fits the 1000 km class; a spec half-length of 30 km does not."""
    cfg = replace(default_config(), beam=BeamConfig(bw_deg, bw_deg))
    pack, specs = one_look(cfg, sky_at(range_m=975_000.0))
    (spec,) = specs.values()
    wide = replace(spec, gate_half_length_m=30_000.0)
    table_gate = compile_frame(EXPERIMENT, FRAME_K, T_FRAME_US, pack, specs, cfg).body.looks[0]
    assert table_gate.gate_end_m == 995_000  # the table's half-length: fine
    with pytest.raises(CompileInputInvalid) as raised:
        compile_frame(EXPERIMENT, FRAME_K, T_FRAME_US, pack, {7: wide}, cfg)
    assert raised.value.field == "gate_end_m"
    assert raised.value.demand_id == 7
    assert "1005000" in str(raised.value) or "1005000.0" in str(raised.value)


def test_a_gate_that_opens_inside_the_blind_range_is_a_typed_error() -> None:
    table = table_from_limits([250_000.0, 500_000.0, 2_020_000.0], H_M, 100, 100, 0.10)
    cfg = replace(default_config(), waveforms=table)
    pack, specs = one_look(cfg, sky_at(range_m=45_000.0), n_pulses=1)
    with pytest.raises(CompileInputInvalid) as raised:  # floor(45 000 - 20 000) < 29 979 m
        compile_frame(EXPERIMENT, FRAME_K, T_FRAME_US, pack, specs, cfg)
    assert raised.value.field == "gate_start_m"
    far_pack, far_specs = one_look(cfg, sky_at(range_m=60_000.0), n_pulses=1)
    plan = compile_frame(EXPERIMENT, FRAME_K, T_FRAME_US, far_pack, far_specs, cfg)
    assert plan.body.looks[0].gate_start_m == 40_000


def test_a_frame_with_a_bad_gate_is_not_half_compiled() -> None:
    cfg = default_config()
    pack, specs = one_look(cfg, sky_at(range_m=975_000.0))
    (spec,) = specs.values()
    with pytest.raises(CompileInputInvalid):
        compile_frame(
            EXPERIMENT,
            FRAME_K,
            T_FRAME_US,
            pack,
            {7: replace(spec, gate_half_length_m=30_000.0)},
            cfg,
        )
