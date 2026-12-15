"""PLT-G06: gitleaks finds nothing in the committed tree or in the history; `.env` is untracked.

Golden source: loop_dev_plan/golden_tests/GT_PLATFORM.md (PLT-G06). The tree is the committed
HEAD (`git archive`), so a developer's untracked `.env` and `secrets/` are not scanned: they are
proved untracked and ignored instead. A planted secret shows the scanner is really looking.
The binary comes from scripts/find_gitleaks.py (PATH, $GITLEAKS or the pre-commit build).
"""

from __future__ import annotations

import io
import subprocess
import tarfile
from pathlib import Path

import pytest
from tests.golden.conftest import REPO_ROOT

pytestmark = pytest.mark.gate("PLT-G06")

TIMEOUT_S = 25
EXIT_CLEAN, EXIT_LEAKS = 0, 1
SECRET_PATHS = (".env", "secrets", "id_rsa", "id_ed25519")


def run(argv: list[str], cwd: Path = REPO_ROOT) -> subprocess.CompletedProcess[str]:
    return subprocess.run(  # noqa: S603 -- fixed argv
        argv, cwd=cwd, capture_output=True, text=True, check=False, timeout=TIMEOUT_S
    )


@pytest.fixture(scope="module")
def gitleaks() -> str:
    found = run(["python3", "-I", str(REPO_ROOT / "scripts" / "find_gitleaks.py")])
    assert found.returncode == 0, found.stderr
    return found.stdout.strip()


def scan_dir(gitleaks: str, directory: Path) -> subprocess.CompletedProcess[str]:
    argv = [gitleaks, "dir", "--no-banner", "--redact", "--exit-code", "1", str(directory)]
    return run(argv)


def export_head(destination: Path) -> None:
    archive = subprocess.run(
        ["git", "archive", "HEAD"],  # noqa: S607 -- git from PATH is the project tool
        cwd=REPO_ROOT,
        capture_output=True,
        check=True,
        timeout=TIMEOUT_S,
    )
    with tarfile.open(fileobj=io.BytesIO(archive.stdout)) as tar:
        tar.extractall(destination, filter="data")


def test_the_committed_tree_has_no_secret(gitleaks: str, tmp_path: Path) -> None:
    export_head(tmp_path)
    result = scan_dir(gitleaks, tmp_path)
    assert result.returncode == EXIT_CLEAN, result.stdout + result.stderr


def test_the_history_has_no_secret(gitleaks: str) -> None:
    argv = [gitleaks, "git", "--no-banner", "--redact", "--exit-code", "1", str(REPO_ROOT)]
    result = run(argv)
    assert result.returncode == EXIT_CLEAN, result.stdout + result.stderr


def test_a_planted_secret_is_found(gitleaks: str, tmp_path: Path) -> None:
    # Assembled at run time so this file itself holds no secret-looking literal.
    key = "AKIA" + "QYLPMN5HHHFPZAM2"
    (tmp_path / "settings.py").write_text(f'AWS_ACCESS_KEY_ID = "{key}"\n', encoding="utf-8")
    result = scan_dir(gitleaks, tmp_path)
    assert result.returncode == EXIT_LEAKS
    assert key not in result.stdout + result.stderr  # --redact


def test_dot_env_and_the_secret_files_are_not_tracked() -> None:
    tracked = run(["git", "ls-files"]).stdout.splitlines()
    leaked = [
        path
        for path in tracked
        if any(Path(path).name == name or path.startswith(f"{name}/") for name in SECRET_PATHS)
    ]
    assert leaked == []
    ignored = run(["git", "check-ignore", ".env", "secrets/db_root_password"])
    assert ignored.returncode == EXIT_CLEAN, ignored.stderr
