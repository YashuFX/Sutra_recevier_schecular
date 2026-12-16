"""The plan digest of a compiled frame (P05 D6, D8, DEC-029 rule 5): body bytes only."""

from __future__ import annotations

import hashlib
from dataclasses import replace

from tests.fixtures.compiling import FRAME_K, T_FRAME_US, default_config, one_look

from srs.domain.compiler.compile import compile_frame
from srs.domain.icd.frame_plan import pack_frame_plan_body
from srs.domain.orbit.cue import CueModel

EXPERIMENT = 42


def test_the_digest_is_the_sha256_of_the_encoded_unfragmented_body() -> None:
    cfg = default_config()
    pack, specs = one_look(cfg, n_rx=7)
    plan = compile_frame(EXPERIMENT, FRAME_K, T_FRAME_US, pack, specs, cfg)
    assert plan.sha256 == hashlib.sha256(pack_frame_plan_body(plan.body)).hexdigest()
    assert len(pack_frame_plan_body(plan.body)) == 20 + 40 + 4 * 7


def test_two_plans_equal_on_the_wire_but_with_different_cue_metadata_have_one_digest() -> None:
    """D8: the DEGRADED reasons are plan metadata outside the digest; the board never sees them."""
    degraded = default_config()  # the fixture TLE is years old: STALE_TLE, BOX_TOO_WIDE
    fine = replace(degraded, cue_model=CueModel(3.0, 1000.0, 0.0, 0.0, None))
    pack, specs = one_look(degraded)
    plan_a = compile_frame(EXPERIMENT, FRAME_K, T_FRAME_US, pack, specs, degraded)
    plan_b = compile_frame(EXPERIMENT, FRAME_K, T_FRAME_US, pack, specs, fine)
    assert plan_a.looks[0].cue.degraded
    assert not plan_b.looks[0].cue.degraded
    assert plan_a.looks[0].cue != plan_b.looks[0].cue
    assert plan_a.body == plan_b.body
    assert plan_a.sha256 == plan_b.sha256
    assert plan_a.body.flags == plan_b.body.flags == 0


def test_the_same_inputs_give_the_same_plan_twice() -> None:
    cfg = default_config()
    pack, specs = one_look(cfg, n_rx=7)
    first = compile_frame(EXPERIMENT, FRAME_K, T_FRAME_US, pack, specs, cfg)
    second = compile_frame(EXPERIMENT, FRAME_K, T_FRAME_US, pack, specs, cfg)
    assert pack_frame_plan_body(first.body) == pack_frame_plan_body(second.body)
    assert first.sha256 == second.sha256


def test_a_different_experiment_or_frame_start_changes_the_digest() -> None:
    cfg = default_config()
    pack, specs = one_look(cfg)
    base = compile_frame(EXPERIMENT, FRAME_K, T_FRAME_US, pack, specs, cfg)
    other_experiment = compile_frame(EXPERIMENT + 1, FRAME_K, T_FRAME_US, pack, specs, cfg)
    assert other_experiment.sha256 != base.sha256
    assert other_experiment.body.looks == base.body.looks  # look ids are per experiment (DEC-030)
