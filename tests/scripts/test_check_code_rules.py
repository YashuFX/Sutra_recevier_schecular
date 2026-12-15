"""check_code_rules: module and function size, banned names, marker ids (RULES R3.3, R3.10)."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "check_code_rules.py"
TIMEOUT_S = 30
MARKER = "TO" + "DO"  # spelled in two parts so this file is not itself a finding


def run_script(*paths: Path) -> subprocess.CompletedProcess[str]:
    argv = [sys.executable, "-I", str(SCRIPT), *map(str, paths)]
    return subprocess.run(  # noqa: S603 -- fixed argv
        argv, capture_output=True, text=True, check=False, timeout=TIMEOUT_S
    )


def function_of(lines: int) -> str:
    body = "\n".join("    x = 1" for _ in range(lines - 1))
    return f"def f() -> None:\n{body}\n"


def test_a_clean_module_passes(tmp_path: Path) -> None:
    (tmp_path / "ok.py").write_text(function_of(40), "utf-8")
    result = run_script(tmp_path)
    assert result.returncode == 0, result.stdout
    assert "0 violation(s)" in result.stdout


def test_a_function_over_40_lines_fails(tmp_path: Path) -> None:
    (tmp_path / "long_fn.py").write_text(function_of(41), "utf-8")
    result = run_script(tmp_path)
    assert result.returncode == 1
    assert "f() has 41 lines > 40" in result.stdout


def test_a_method_and_an_async_function_are_measured_too(tmp_path: Path) -> None:
    method = "class A:\n" + "".join(f"    {line}\n" for line in function_of(41).splitlines())
    (tmp_path / "m.py").write_text(method, "utf-8")
    (tmp_path / "a.py").write_text("async " + function_of(41), "utf-8")
    result = run_script(tmp_path)
    assert result.stdout.count("lines > 40") == 2


def test_a_module_over_400_lines_fails(tmp_path: Path) -> None:
    (tmp_path / "big.py").write_text("x = 1\n" * 401, "utf-8")
    result = run_script(tmp_path)
    assert result.returncode == 1
    assert "401 lines > 400" in result.stdout


def test_banned_module_names_fail(tmp_path: Path) -> None:
    for name in ("utils.py", "helpers.py", "misc.py"):
        (tmp_path / name).write_text("x = 1\n", "utf-8")
    result = run_script(tmp_path)
    assert result.stdout.count("module name is banned") == 3


def test_a_work_marker_needs_an_id(tmp_path: Path) -> None:
    (tmp_path / "bad.py").write_text(f"# {MARKER}: later\n", "utf-8")
    (tmp_path / "good.py").write_text(f"# {MARKER}(DEC-010): later\n", "utf-8")
    result = run_script(tmp_path)
    assert result.returncode == 1
    assert "bad.py:1: " + MARKER + " without an id" in result.stdout
    assert "good.py" not in result.stdout


def test_the_repository_itself_is_clean() -> None:
    result = run_script()
    assert result.returncode == 0, result.stdout
