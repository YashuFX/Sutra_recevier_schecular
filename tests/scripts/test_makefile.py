"""The Makefile passes the build metadata to compose and keeps the gate steps in order (T9).

Ported from DATS_Samay_Scheduler/tests/scripts/test_makefile.py (RULES R1.6). Only dry runs
(`make -n`) and `print-build-args` are used: nothing here starts Docker.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
MAKE = shutil.which("make")
MAKE_TIMEOUT_S = 25
UTC_STAMP = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")


def make(*args: str, env: dict[str, str] | None = None) -> str:
    if MAKE is None:
        pytest.fail("make is required for the Makefile tests")
    skipped = {"GIT_SHA", "BUILD_TIME_UTC", "MAKELEVEL", "MAKEFLAGS", "MFLAGS"}
    base = {k: v for k, v in os.environ.items() if k not in skipped}
    result = subprocess.run(  # noqa: S603 -- fixed argv
        [MAKE, "-s", "--no-print-directory", *args],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
        timeout=MAKE_TIMEOUT_S,
        env={**base, **(env or {})},
    )
    assert result.returncode == 0, result.stdout + result.stderr
    return result.stdout


def head_sha() -> str:
    result = subprocess.run(
        ["git", "rev-parse", "--short", "HEAD"],  # noqa: S607 -- git from PATH
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=True,
        timeout=MAKE_TIMEOUT_S,
    )
    return result.stdout.strip()


def build_args(env: dict[str, str] | None = None) -> dict[str, str]:
    lines = make("print-build-args", env=env).splitlines()
    return dict(line.split("=", 1) for line in lines)


def test_build_args_default_to_head_sha_and_a_utc_stamp() -> None:
    args = build_args()
    assert args["GIT_SHA"] == head_sha()
    assert UTC_STAMP.match(args["BUILD_TIME_UTC"]), args


def test_build_args_given_in_the_environment_win() -> None:
    args = build_args({"GIT_SHA": "abc1234", "BUILD_TIME_UTC": "2026-01-02T03:04:05Z"})
    assert args == {"GIT_SHA": "abc1234", "BUILD_TIME_UTC": "2026-01-02T03:04:05Z"}


def test_gate_quick_runs_the_static_checks_and_no_database_tests() -> None:
    plan = make("-n", "gate-quick")
    assert 'pytest -m "not integration and not system" --no-cov' in plan
    for step in (
        "ruff check .",
        "ruff format --check .",
        "mypy",
        "lint-imports",
        "scripts/check_code_rules.py",
        "scripts/check_golden_index.py",
        "scripts/export_openapi.py --check",
        "uv lock --check",
    ):
        assert step in plan, step
    assert "docker" not in plan


def test_gate_runs_quick_then_coverage_with_db_test_then_hadolint_then_the_stack() -> None:
    plan = make("-n", "gate")
    order = [
        plan.index('pytest -m "not integration and not system" --no-cov'),
        plan.index("--profile test up --detach --wait"),
        plan.index('pytest -m "not system" --cov -q'),
        plan.index("check_coverage_floors.py"),
        plan.index("hadolint"),
        plan.index("compose up --detach --wait"),
        plan.index("check_stack_health.py"),
    ]
    assert order == sorted(order)


def test_down_never_removes_volumes() -> None:
    plan = make("-n", "down")
    assert "down" in plan
    assert "-v" not in plan.split()
    assert "--volumes" not in plan


def test_the_system_stack_has_its_own_project_and_ports() -> None:
    up = make("-n", "sys-up")
    assert "COMPOSE_PROJECT_NAME=srs_sys" in up
    for port in ("DB_HOST_PORT=58306", "DB_TEST_HOST_PORT=58307", "REDIS_HOST_PORT=58379"):
        assert port in up
    assert "API_HOST_PORT=29080" in up
    assert "--project-name srs_sys" in up
    down = make("-n", "sys-down")
    assert "--project-name srs_sys" in down
    assert "COMPOSE_PROJECT_NAME=srs_sys" in down


def test_clean_clone_gate_target_runs_the_script() -> None:
    assert "scripts/clean_clone_gate.sh" in make("-n", "clean-clone-gate")


@pytest.mark.parametrize(
    "target",
    [
        "bootstrap",
        "up",
        "down",
        "logs",
        "test-up",
        "test",
        "gate-quick",
        "gate",
        "gate-system",
        "gate-all",
        "clean-clone-gate",
    ],
)
def test_the_required_targets_exist(target: str) -> None:
    make("-n", target)


def test_bootstrap_installs_the_hooks_and_creates_missing_secrets() -> None:
    plan = make("-n", "bootstrap")
    assert "uv sync --frozen" in plan
    assert "pre-commit install" in plan
    assert "scripts/gen_dev_secrets.sh" in plan


def test_gate_runs_every_non_system_test_and_the_loop_checks() -> None:
    plan = make("-n", "gate")
    assert 'pytest -m "not system" --cov' in plan
    assert "scripts/check_state.py" in plan
    assert "scripts/check_ports.sh" in plan
    assert "-m system" not in plan  # the clean-clone gate runs `make gate`: no recursion


def test_gate_system_runs_only_the_system_tests_and_gate_all_both() -> None:
    assert "pytest -m system" in make("-n", "gate-system")
    plan = make("-n", "gate-all")
    assert 'pytest -m "not system" --cov' in plan
    assert "pytest -m system" in plan
