"""Inputs of the compiler goldens CMP-01 / CMP-02 (GT_CORE.md, P05): the T2-01 `FramePack`.

The pack is the real Tier 2 answer for the GT_CORE T2-01 inputs (frame 1000, `GT_T2_CONFIG`); each
look gets a `LinearSky` target and `LookSpec` whose dwell is n x 5000 us (the one-class
`T2_TABLE`, PRI 5000), so the golden dwells 10 / 20 ms are whole pulse counts. Every look
asks for the whole 7-beam cluster, so the recorded bytes pin the rx layout as well. Test inputs
only: the product reads `Settings.compiler_config()`.
"""

from __future__ import annotations

import random
from dataclasses import replace

from tests.fixtures.compiling import FRAME_K, T_FRAME_US, spec_of, t2_config
from tests.fixtures.sky import LinearSky
from tests.golden.tier2_fixture import GT_T2_CONFIG, t2_01_demands

from srs.domain.compiler.compile import compile_frame
from srs.domain.compiler.identity import wire_look_id
from srs.domain.compiler.plan import FramePlan
from srs.domain.compiler.spec import LookSpec
from srs.domain.icd.frame_plan import pack_frame_plan_body
from srs.domain.tier2.pack import pack_frame

EXPERIMENT_ID = 42  # ICD-02's experiment
PRI_US = 5_000  # the T2_TABLE class
FULL_CLUSTER = 7


def _sky_of(index: int) -> LinearSky:
    """Look `index` (1-based): a distinct direction inside the fence, 600-690 km, slowly moving."""
    return LinearSky(
        T_FRAME_US,
        az_deg=10.0 + 7.0 * index,
        el_deg=28.0 + 4.0 * index,
        range_m=600_000.0 + 15_000.0 * index,
        az_rate_dps=0.4,
        el_rate_dps=-0.1,
        range_rate_mps=-3_000.0,
    )


def t2_01_plan(shuffle_seed: int | None = None) -> FramePlan:
    """Compile the T2-01 pack; `shuffle_seed` reorders the demands, which must change nothing."""
    demands = [replace(d, n_rx=FULL_CLUSTER) for d in t2_01_demands()]
    if shuffle_seed is not None:
        random.Random(shuffle_seed).shuffle(demands)  # noqa: S311 -- seeded shuffle, not security
    pack = pack_frame(FRAME_K, demands, 0, GT_T2_CONFIG)
    specs: dict[int, LookSpec] = {
        look.look_id: spec_of(_sky_of(look.look_id), 1, look.dwell_us // PRI_US)
        for look in pack.placed
    }
    return compile_frame(EXPERIMENT_ID, FRAME_K, T_FRAME_US, pack, specs, t2_config())


def cmp_02_results() -> list[str]:
    """`<body hex> <sha256>` of the plan for the unshuffled input and three seeded shuffles."""
    plans = [t2_01_plan(None)] + [t2_01_plan(seed) for seed in (1, 2, 3)]
    return [f"{pack_frame_plan_body(p.body).hex()} {p.sha256}" for p in plans]


def cmp_01_ids() -> list[int]:
    """Wire look ids of fixed (experiment, frame, order) triples, via `compile_frame` and direct."""
    plan = t2_01_plan()
    compiled = [look.look_id for look in plan.body.looks]
    direct = [
        wire_look_id(frame, order) for frame in (0, 1, 1000, 2**24 - 1) for order in (0, 1, 139)
    ]
    return compiled + direct
