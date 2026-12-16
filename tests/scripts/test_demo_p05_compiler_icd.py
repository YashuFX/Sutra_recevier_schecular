"""scripts/demo_p05_compiler_icd.py (P05 demo): exit 0 and the last line when every golden holds."""

from __future__ import annotations

import subprocess
import sys

from tests.golden.conftest import REPO_ROOT

SCRIPT = REPO_ROOT / "scripts" / "demo_p05_compiler_icd.py"
TIMEOUT_S = 25
CMP_02_SHA256 = "c4c57ef6d74285084e047d1aab899b7045bd2a23c2d61974f3adde6440722de2"
ICD_02_HEX_HEAD = "a55a03110000000800065f84a0e2bdc0"


def run_demo(source: str | None = None) -> subprocess.CompletedProcess[str]:
    argv = (
        [sys.executable, "-I", str(SCRIPT)]
        if source is None
        else [sys.executable, "-I", "-c", source.replace("__file__", repr(str(SCRIPT)))]
    )
    return subprocess.run(  # noqa: S603 -- fixed argv, interpreter of this venv
        argv, capture_output=True, text=True, check=False, timeout=TIMEOUT_S, cwd=REPO_ROOT
    )


def test_the_demo_passes_with_the_golden_values() -> None:
    result = run_demo()
    assert result.returncode == 0, result.stdout + result.stderr
    assert result.stdout.rstrip().endswith("P05 demo: every golden value ok")
    assert CMP_02_SHA256 in result.stdout
    assert ICD_02_HEX_HEAD in result.stdout
    assert "FAIL" not in result.stdout


def test_the_demo_exits_non_zero_when_a_recorded_value_differs() -> None:
    text = SCRIPT.read_text(encoding="utf-8")
    mutated = text.replace(f'RECORDED_CMP_02 = "{CMP_02_SHA256[:-1]}2"', 'RECORDED_CMP_02 = "00"')
    assert mutated != text
    result = run_demo(mutated)
    assert result.returncode == 1, result.stdout + result.stderr
    assert "FAIL" in result.stdout


def test_the_demo_exits_non_zero_when_the_icd_vector_differs() -> None:
    text = SCRIPT.read_text(encoding="utf-8")
    mutated = text.replace('"a55a03110000000800065f84a0e2bdc0', '"a55a03110000000900065f84a0e2bdc0')
    assert mutated != text
    result = run_demo(mutated)
    assert result.returncode == 1, result.stdout + result.stderr
    assert "FAIL" in result.stdout
