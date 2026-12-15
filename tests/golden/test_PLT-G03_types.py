"""PLT-G03: `mypy --strict` gives 0 errors on backend, hwsim and contracts.

Golden source: loop_dev_plan/golden_tests/GT_PLATFORM.md (PLT-G03). The `files` and the strict
settings are in pyproject.toml; this test pins both and runs mypy with them.
"""

from __future__ import annotations

import subprocess
import sys
import tomllib
from typing import Any

import pytest
from tests.golden.conftest import REPO_ROOT

pytestmark = pytest.mark.gate("PLT-G03")

MYPY_TIMEOUT_S = (
    240  # a cold cache checks every module; the default 30 s pytest-timeout is too short
)


def mypy_config() -> dict[str, Any]:
    config = tomllib.loads((REPO_ROOT / "pyproject.toml").read_text("utf-8"))
    return dict(config["tool"]["mypy"])


def test_mypy_is_strict_and_covers_the_three_packages() -> None:
    config = mypy_config()
    assert config["strict"] is True
    files = " ".join(config["files"])
    for package in ("backend/src", "hwsim/src", "contracts/src"):
        assert package in files, package


@pytest.mark.timeout(MYPY_TIMEOUT_S)
def test_mypy_reports_no_error() -> None:
    result = subprocess.run(
        [sys.executable, "-m", "mypy"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
        timeout=MYPY_TIMEOUT_S,
    )
    assert result.returncode == 0, result.stdout + result.stderr
