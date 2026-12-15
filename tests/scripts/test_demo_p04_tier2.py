"""scripts/demo_p04_tier2.py (P04 demo): exit 0 and the closing line when every golden holds."""

from __future__ import annotations

import subprocess
import sys

from tests.golden.conftest import REPO_ROOT

SCRIPT = REPO_ROOT / "scripts" / "demo_p04_tier2.py"
TIMEOUT_S = 25


def run_demo(source: str | None = None) -> subprocess.CompletedProcess[str]:
    argv = (
        [sys.executable, "-I", str(SCRIPT)]
        if source is None
        else [sys.executable, "-I", "-c", source]
    )
    return subprocess.run(  # noqa: S603 -- fixed argv, interpreter of this venv
        argv, capture_output=True, text=True, check=False, timeout=TIMEOUT_S, cwd=REPO_ROOT
    )


def test_the_demo_passes_with_the_golden_values() -> None:
    result = run_demo()
    assert result.returncode == 0, result.stdout + result.stderr
    assert result.stdout.rstrip().endswith("P04 demo: every golden value ok")
    assert "b020c3e041c2fe44945d2e8b3283cb8ed30a30e26b61bfa1bbbaa7de7b0cf4c5" in result.stdout


def test_the_demo_exits_non_zero_when_a_value_differs() -> None:
    mutated = SCRIPT.read_text(encoding="utf-8").replace('("T3", 30_200)', '("T3", 30_201)')
    assert mutated != SCRIPT.read_text(encoding="utf-8")
    result = run_demo(mutated)
    assert result.returncode == 1, result.stdout + result.stderr
    assert "FAIL" in result.stdout
