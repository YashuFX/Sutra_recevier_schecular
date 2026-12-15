"""Print the path of the gitleaks binary for the PLT-G06 test.

Ported from DATS_Samay_Scheduler/scripts/find_gitleaks.py (RULES R1.6).

Lookup order, first hit wins:
1. `$GITLEAKS`, an explicit path; if it is not an executable file that is an error (no fallback).
2. `gitleaks` on `PATH`.
3. The binary pre-commit built for the exact `repo` + `rev` pinned in `.pre-commit-config.yaml`,
   found through pre-commit's own cache database (`$PRE_COMMIT_HOME/db.db`, default
   `~/.cache/pre-commit`), never through a directory glob.
Exit 0 and the path on stdout, or exit 1 and a message naming the pinned version on stderr.
"""

from __future__ import annotations

import os
import re
import shutil
import sqlite3
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
PRE_COMMIT_CONFIG = REPO_ROOT / ".pre-commit-config.yaml"
GITLEAKS_REPO = "https://github.com/gitleaks/gitleaks"
_PIN = re.compile(
    r"repo:\s*" + re.escape(GITLEAKS_REPO) + r"\s*\n\s*rev:\s*(?P<rev>\S+)", re.MULTILINE
)


def pinned_rev(config: Path = PRE_COMMIT_CONFIG) -> str | None:
    """The `rev` of the gitleaks hook in the pre-commit config, or None."""
    match = _PIN.search(config.read_text(encoding="utf-8"))
    return match.group("rev") if match else None


def is_executable(path: Path) -> bool:
    return path.is_file() and os.access(path, os.X_OK)


def from_pre_commit(rev: str, home: Path) -> Path | None:
    """The gitleaks binary pre-commit built for `rev`, via its cache database."""
    database = home / "db.db"
    if not database.is_file():
        return None
    connection = sqlite3.connect(f"file:{database}?mode=ro", uri=True)
    try:
        row = connection.execute(
            "SELECT path FROM repos WHERE repo = ? AND ref = ?", (GITLEAKS_REPO, rev)
        ).fetchone()
    finally:
        connection.close()
    if row is None:
        return None
    candidates = sorted(Path(row[0]).glob("golangenv-*/bin/gitleaks"))
    return next((c for c in candidates if is_executable(c)), None)


def find() -> tuple[Path | None, str]:
    """(binary, error message). The message is empty when a binary was found."""
    explicit = os.environ.get("GITLEAKS")
    if explicit:
        path = Path(explicit)
        if is_executable(path):
            return path, ""
        return None, f"GITLEAKS={explicit} is not an executable file"
    on_path = shutil.which("gitleaks")
    if on_path:
        return Path(on_path), ""
    rev = pinned_rev()
    home = Path(os.environ.get("PRE_COMMIT_HOME") or Path.home() / ".cache" / "pre-commit")
    built = from_pre_commit(rev, home) if rev else None
    if built:
        return built, ""
    return None, (
        f"gitleaks {rev or '(pin not found in .pre-commit-config.yaml)'} not found: put gitleaks "
        "on PATH, set GITLEAKS=/path/to/gitleaks, or run 'make bootstrap' "
        "(pre-commit builds the pinned version)"
    )


def main() -> int:
    binary, error = find()
    if binary is None:
        sys.stderr.write(f"find_gitleaks: {error}\n")
        return 1
    sys.stdout.write(f"{binary}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
