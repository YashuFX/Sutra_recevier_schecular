"""Shared helpers for the golden gate tests: run import-linter on the repo or on a copy.

Ported from DATS_Samay_Scheduler/tests/golden/conftest.py (RULES R1.6), reduced to the
import-linter helpers that P00 S1 needs.
"""

from __future__ import annotations

import configparser
import os
import shutil
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
IMPORTLINTER_CONFIG = REPO_ROOT / ".importlinter"
PACKAGE_SRC_DIRS = (
    REPO_ROOT / "contracts" / "src" / "srs_contracts",
    REPO_ROOT / "backend" / "src" / "srs",
    REPO_ROOT / "hwsim" / "src" / "srs_hwsim",
)
CUSTOM_CONTRACTS = REPO_ROOT / "scripts" / "importlinter_contracts.py"
LINT_IMPORTS = Path(sys.executable).parent / "lint-imports"
CONTRACT_SECTION_PREFIX = "importlinter:contract:"

# (exit code, combined stdout + stderr with all whitespace runs collapsed to one space:
# lint-imports wraps long contract names at the terminal width)
LintResult = tuple[int, str]
LintRunner = Callable[[Path, Path | None], LintResult]
LINT_TIMEOUT_S = 25  # below the 30 s pytest-timeout, so a hang fails with a clear error


def run_lint_imports(cwd: Path, python_path: Path | None = None) -> LintResult:
    """Run lint-imports with the config in `cwd`; `python_path` shadows the installed packages."""
    env = dict(os.environ)
    env.pop("PYTHONPATH", None)
    if python_path is not None:
        env["PYTHONPATH"] = str(python_path)
    argv = [str(LINT_IMPORTS), "--config", str(cwd / ".importlinter"), "--no-cache"]
    result = subprocess.run(  # noqa: S603 -- fixed argv, tool from this venv
        argv, cwd=cwd, env=env, capture_output=True, text=True, check=False, timeout=LINT_TIMEOUT_S
    )
    return result.returncode, " ".join((result.stdout + result.stderr).split())


def contract_names() -> dict[str, str]:
    """Map contract id (section suffix) to its human name, read from `.importlinter`."""
    parser = configparser.ConfigParser()
    parser.read(IMPORTLINTER_CONFIG, encoding="utf-8")
    return {
        section.removeprefix(CONTRACT_SECTION_PREFIX): parser[section]["name"]
        for section in parser.sections()
        if section.startswith(CONTRACT_SECTION_PREFIX)
    }


def copy_workspace(destination: Path) -> Path:
    """Copy the package sources, the config and the custom contract; return the src dir."""
    src_root = destination / "src"
    for package_dir in PACKAGE_SRC_DIRS:
        shutil.copytree(
            package_dir,
            src_root / package_dir.name,
            ignore=shutil.ignore_patterns("__pycache__"),
        )
    shutil.copy2(IMPORTLINTER_CONFIG, destination / ".importlinter")
    (destination / "scripts").mkdir()
    shutil.copy2(CUSTOM_CONTRACTS, destination / "scripts" / CUSTOM_CONTRACTS.name)
    return src_root


@pytest.fixture
def workspace_copy(tmp_path: Path) -> Path:
    """A throwaway copy of the package sources that a test may plant violations in."""
    return copy_workspace(tmp_path)


@pytest.fixture
def lint_imports() -> LintRunner:
    """Run lint-imports: `lint_imports(cwd, python_path)` -> (exit code, output)."""
    return run_lint_imports


@pytest.fixture
def contracts() -> dict[str, str]:
    """Contract id -> name, as declared in `.importlinter`."""
    return contract_names()
