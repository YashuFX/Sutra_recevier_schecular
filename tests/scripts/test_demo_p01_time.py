"""scripts/demo_p01_time.py (P01 demo, N6): exit 0 and print DEMO OK when every golden matches."""

from __future__ import annotations

import subprocess
import sys

from tests.golden.conftest import REPO_ROOT

SCRIPT = REPO_ROOT / "scripts" / "demo_p01_time.py"
TIMEOUT_S = 20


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
    assert "DEMO OK" in result.stdout
    assert "1793873190300000" in result.stdout  # frame 903 executes at 10:06:30.300


def test_the_demo_exits_non_zero_when_a_value_differs() -> None:
    mutated = SCRIPT.read_text(encoding="utf-8").replace(
        'check("first empty frame", paused.first_empty_frame, 603)',
        'check("first empty frame", paused.first_empty_frame, 604)',
    )
    assert mutated != SCRIPT.read_text(encoding="utf-8")
    result = run_demo(mutated)
    assert result.returncode == 1, result.stdout + result.stderr
    assert "DEMO FAILED" in result.stdout
