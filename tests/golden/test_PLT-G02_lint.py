"""PLT-G02: `ruff check` and `ruff format --check` give 0 issues.

Golden source: loop_dev_plan/golden_tests/GT_PLATFORM.md (PLT-G02). Runs the ruff of this
environment over the whole repository with the configuration in pyproject.toml.
"""

from __future__ import annotations

import subprocess
import sys

import pytest
from tests.golden.conftest import REPO_ROOT

pytestmark = pytest.mark.gate("PLT-G02")

TIMEOUT_S = 25


def ruff(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(  # noqa: S603 -- fixed argv, tool from this venv
        [sys.executable, "-m", "ruff", *args, "."],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
        timeout=TIMEOUT_S,
    )


def test_ruff_check_finds_nothing() -> None:
    result = ruff("check")
    assert result.returncode == 0, result.stdout + result.stderr


def test_ruff_format_check_finds_nothing() -> None:
    result = ruff("format", "--check")
    assert result.returncode == 0, result.stdout + result.stderr
