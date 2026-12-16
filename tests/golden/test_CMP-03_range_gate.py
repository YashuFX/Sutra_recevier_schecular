"""CMP-03: range gate. Golden source: GT_CORE.md (CMP-03).

Predicted range 865 000 m, cue half-length 20 000 m gives the gate 845 000 - 885 000 m (the ICD-02
values), compiled through `compile_frame` from a target at that range and by the pure rounding
function. The values are exact integers, so the floor / ceil rule never moves them; a fractional
range shows the widening direction (unit tests and the mutation tests cover it further).
"""

from __future__ import annotations

import pytest
from tests.fixtures.compiling import FRAME_K, T_FRAME_US, default_config, one_look, sky_at

from srs.domain.compiler.compile import compile_frame
from srs.domain.compiler.geometry import range_gate_m

pytestmark = pytest.mark.gate("CMP-03")

PREDICTED_RANGE_M = 865_000.0
HALF_LENGTH_M = 20_000.0
EXPECTED_GATE_M = (845_000, 885_000)


def test_cmp_03_the_pure_gate_is_845000_to_885000() -> None:
    assert range_gate_m(PREDICTED_RANGE_M, HALF_LENGTH_M) == EXPECTED_GATE_M


def test_cmp_03_a_compiled_look_at_865_km_carries_that_gate() -> None:
    cfg = default_config()
    assert cfg.waveforms.gate_half_length_m == HALF_LENGTH_M  # the table's half-length
    pack, specs = one_look(cfg, sky_at(range_m=PREDICTED_RANGE_M))
    plan = compile_frame(42, FRAME_K, T_FRAME_US, pack, specs, cfg)
    (look,) = plan.body.looks
    assert (look.gate_start_m, look.gate_end_m) == EXPECTED_GATE_M


def test_cmp_03_a_spec_half_length_overrides_the_table() -> None:
    cfg = default_config()
    pack, specs = one_look(cfg, sky_at(range_m=PREDICTED_RANGE_M))
    (spec,) = specs.values()
    narrower = type(spec)(spec.target, spec.waveform_id, spec.n_pulses, 5_000.0)
    plan = compile_frame(42, FRAME_K, T_FRAME_US, pack, {7: narrower}, cfg)
    assert (plan.body.looks[0].gate_start_m, plan.body.looks[0].gate_end_m) == (860_000, 870_000)
