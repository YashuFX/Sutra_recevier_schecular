"""T1-06: determinism. Golden source: GT_CORE.md (T1-06).

The T1-03 inputs in 3 shuffled orders, in 2 processes (`PYTHONHASHSEED` 0 and 1): the canonical
JSON sha256 of the `Tier1Result` is identical in all six runs, and equals the recorded value.
The recorded hash pins the canonical form (`domain/tier1/result.py`): a change needs an ADR.
"""

from __future__ import annotations

import os
import subprocess
import sys

import pytest
from tests.golden.conftest import REPO_ROOT
from tests.golden.tier1_fixture import t1_06_hashes

pytestmark = pytest.mark.gate("T1-06")

RECORDED_SHA256 = "08421b49b84dd74cee475aa38a46c6272955554b9605fc8c788673768f08f92f"
PRINT_HASHES = "from tests.golden.tier1_fixture import t1_06_hashes; print(*t1_06_hashes())"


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


def test_t1_06_three_orders_two_processes_give_one_hash() -> None:
    runs = [t1_06_hashes(), _hashes_in_new_process(0), _hashes_in_new_process(1)]
    assert all(len(run) == 3 for run in runs)
    assert {digest for run in runs for digest in run} == {RECORDED_SHA256}
