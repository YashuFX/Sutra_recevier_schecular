"""CMP-02: FramePlan bytes. Golden source: GT_CORE.md (CMP-02).

The same `FramePack` (the T2-01 answer, every look with the 7-beam cluster) compiles to identical
body bytes and the same sha256 in this process and in two fresh ones (`PYTHONHASHSEED` 0 and 1),
and whatever order the demands arrived in (4 input orders). GT_CORE: "records its own when first
built; a change needs an ADR": `RECORDED_SHA256` was recorded at P05 S1 (not yet reproduced by a
Reviewer) and pins the compiler output: the rounding, the rx layout and the body layout. The body
bytes are the FRAME_PLAN payload (`icd/frame_plan.py`); the digest excludes seq / timestamp / frag.
"""

from __future__ import annotations

import os
import subprocess
import sys

import pytest
from tests.golden.compiler_fixture import cmp_02_results
from tests.golden.conftest import REPO_ROOT

pytestmark = pytest.mark.gate("CMP-02")

RECORDED_SHA256 = "c4c57ef6d74285084e047d1aab899b7045bd2a23c2d61974f3adde6440722de2"
BODY_BYTES = 20 + 5 * (40 + 7 * 4)  # body header + five looks with seven rx entries each
PRINT_RESULTS = (
    "from tests.golden.compiler_fixture import cmp_02_results; print(*cmp_02_results(), sep='\\n')"
)


def _results_in_new_process(hash_seed: int) -> list[str]:
    env = {**os.environ, "PYTHONHASHSEED": str(hash_seed)}
    done = subprocess.run(  # noqa: S603 -- our own interpreter and a fixed program text
        [sys.executable, "-c", PRINT_RESULTS],
        cwd=REPO_ROOT,
        env=env,
        capture_output=True,
        text=True,
        check=True,
        timeout=60,
    )
    return done.stdout.splitlines()


def test_cmp_02_one_body_and_one_sha256_in_every_process_and_input_order() -> None:
    runs = [cmp_02_results(), _results_in_new_process(0), _results_in_new_process(1)]
    assert all(len(run) == 4 for run in runs)  # unshuffled + 3 seeded shuffles
    assert len({line for run in runs for line in run}) == 1
    body_hex, sha256 = runs[0][0].split()
    assert sha256 == RECORDED_SHA256
    assert len(bytes.fromhex(body_hex)) == BODY_BYTES
