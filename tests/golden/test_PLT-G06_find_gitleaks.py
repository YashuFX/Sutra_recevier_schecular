"""scripts/find_gitleaks.py finds gitleaks without a directory glob (PLT-G06).

Ported from DATS_Samay_Scheduler/tests/scripts/test_find_gitleaks.py (RULES R1.6).
"""

from __future__ import annotations

import sqlite3
import subprocess
from pathlib import Path

import pytest

pytestmark = pytest.mark.gate("PLT-G06")

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "find_gitleaks.py"
TIMEOUT_S = 25
REPO_URL = "https://github.com/gitleaks/gitleaks"
SYSTEM_PATH = "/usr/bin:/bin"
EXEC_MODE = 0o755


def run_script(env: dict[str, str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(  # noqa: S603 -- fixed argv
        ["python3", "-I", str(SCRIPT)],  # noqa: S607 -- python3 from PATH
        capture_output=True,
        text=True,
        check=False,
        timeout=TIMEOUT_S,
        env={"PATH": SYSTEM_PATH, **env},
    )


def fake_binary(directory: Path, name: str = "gitleaks") -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    binary = directory / name
    binary.write_text("#!/bin/sh\n", encoding="utf-8")
    binary.chmod(EXEC_MODE)
    return binary


def pre_commit_home(home: Path, rev: str, checkout: Path) -> None:
    home.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(home / "db.db")
    try:
        connection.execute("CREATE TABLE repos (repo TEXT, ref TEXT, path TEXT)")
        connection.execute("INSERT INTO repos VALUES (?, ?, ?)", (REPO_URL, rev, str(checkout)))
        connection.commit()
    finally:
        connection.close()


def pinned() -> str:
    config = Path(__file__).resolve().parents[2] / ".pre-commit-config.yaml"
    text = config.read_text(encoding="utf-8")
    return text.split(f"repo: {REPO_URL}")[1].split("rev:")[1].split()[0]


def test_explicit_variable_wins(tmp_path: Path) -> None:
    binary = fake_binary(tmp_path / "x")
    result = run_script({"GITLEAKS": str(binary), "PATH": f"{tmp_path / 'y'}:{SYSTEM_PATH}"})
    assert result.stdout.strip() == str(binary)


def test_explicit_variable_that_is_not_executable_is_an_error(tmp_path: Path) -> None:
    result = run_script({"GITLEAKS": str(tmp_path / "missing")})
    assert result.returncode == 1
    assert "is not an executable file" in result.stderr


def test_path_is_used_before_the_pre_commit_cache(tmp_path: Path) -> None:
    binary = fake_binary(tmp_path / "bin")
    result = run_script({"PATH": f"{tmp_path / 'bin'}:{SYSTEM_PATH}", "PRE_COMMIT_HOME": "/none"})
    assert result.stdout.strip() == str(binary)


def test_pre_commit_build_for_the_pinned_rev_is_found_by_database(tmp_path: Path) -> None:
    wrong = tmp_path / "repoWRONG"
    fake_binary(wrong / "golangenv-default" / "bin")
    right = tmp_path / "repoRIGHT"
    binary = fake_binary(right / "golangenv-default" / "bin")
    pre_commit_home(tmp_path / "home", pinned(), right)
    result = run_script({"PRE_COMMIT_HOME": str(tmp_path / "home")})
    assert result.stdout.strip() == str(binary)


def test_a_cache_with_only_another_rev_is_an_error_naming_the_pin(tmp_path: Path) -> None:
    other = tmp_path / "repoOTHER"
    fake_binary(other / "golangenv-default" / "bin")
    pre_commit_home(tmp_path / "home", "v0.0.1", other)
    result = run_script({"PRE_COMMIT_HOME": str(tmp_path / "home")})
    assert result.returncode == 1
    assert pinned() in result.stderr


def test_no_cache_at_all_is_an_error_with_the_three_ways_out(tmp_path: Path) -> None:
    result = run_script({"PRE_COMMIT_HOME": str(tmp_path / "empty")})
    assert result.returncode == 1
    for hint in ("PATH", "GITLEAKS=", "make bootstrap"):
        assert hint in result.stderr
