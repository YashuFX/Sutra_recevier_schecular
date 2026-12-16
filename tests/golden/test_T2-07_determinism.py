"""T2-07: determinism. Golden source: GT_CORE.md (T2-07).

The T2-01 inputs in 3 shuffled orders, in this process plus two fresh processes (`PYTHONHASHSEED`
0 and 1): the canonical JSON sha256 of the `FramePack` is identical in all nine runs, and equals
the recorded value. The
recorded hash pins the canonical form (`domain/tier2/canonical.py`): a change needs an ADR. The
value was also rebuilt by hand from the T2-01 expectations (stdlib JSON text, `python3 -I`).
"""

from __future__ import annotations

import os
import subprocess
import sys

import pytest
from tests.golden.conftest import REPO_ROOT
from tests.golden.tier2_fixture import t2_07_hashes

pytestmark = pytest.mark.gate("T2-07")

RECORDED_SHA256 = "b020c3e041c2fe44945d2e8b3283cb8ed30a30e26b61bfa1bbbaa7de7b0cf4c5"
PRINT_HASHES = "from tests.golden.tier2_fixture import t2_07_hashes; print(*t2_07_hashes())"


def _hashes_in_new_process(hash_seed: int) -> list[str]:
    env = {**os.environ, "PYTHONHASHSEED": str(hash_seed)}
    done = subprocess.run(  # noqa: S603 -- our own interpreter and a fixed program text
        [sys.executable, "-c", PRINT_HASHES],
        cwd=REPO_ROOT,
        env=env,
        capture_output=True,
        text=True,
        check=True,
        timeout=60,
    )
    return done.stdout.split()


def test_t2_07_three_orders_two_processes_give_one_hash() -> None:
    runs = [t2_07_hashes(), _hashes_in_new_process(0), _hashes_in_new_process(1)]
    assert all(len(run) == 3 for run in runs)
    assert {digest for run in runs for digest in run} == {RECORDED_SHA256}
