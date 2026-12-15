"""PLT-G11: a planted `datetime.now()` or `time.time()` outside core/clock.py fails ruff.

Golden source: loop_dev_plan/golden_tests/GT_PLATFORM.md (PLT-G11). The planted modules are
written to tmp_path and checked with the repository's own ruff configuration, so the
repository is untouched. `core/clock.py` is the only file let off (RULES R3.7).
"""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from tests.golden.conftest import REPO_ROOT

pytestmark = pytest.mark.gate("PLT-G11")

RUFF_TIMEOUT_S = 25
EXIT_CLEAN, EXIT_FINDINGS = 0, 1

BANNED_SOURCES = [
    "import datetime\n\nSTAMP = datetime.datetime.now()\n",
    "from datetime import datetime\n\nSTAMP = datetime.now()\n",
    "from datetime import UTC, datetime\n\nSTAMP = datetime.now(UTC)\n",
    "import datetime\n\nSTAMP = datetime.datetime.utcnow()\n",
    "import datetime\n\nSTAMP = datetime.datetime.today()\n",
    "import datetime\n\nSTAMP = datetime.date.today()\n",
    "import time\n\nSTAMP = time.time()\n",
    "import time\n\nSTAMP = time.time_ns()\n",
    "import time\n\nSTAMP = time.monotonic_ns() - time.time()\n",
]


def ruff(root: Path, relative: str) -> subprocess.CompletedProcess[str]:
    """Run ruff in `root` with a copy of the repository config (per-file globs are relative)."""
    shutil.copy2(REPO_ROOT / "pyproject.toml", root / "pyproject.toml")
    argv = [sys.executable, "-m", "ruff", "check", "--no-cache", relative]
    return subprocess.run(  # noqa: S603 -- fixed argv, tool from this venv
        argv, cwd=root, capture_output=True, text=True, check=False, timeout=RUFF_TIMEOUT_S
    )


def write(root: Path, relative: str, source: str) -> str:
    module = root / relative
    module.parent.mkdir(parents=True, exist_ok=True)
    module.write_text(source, encoding="utf-8")
    return relative


@pytest.mark.parametrize("source", BANNED_SOURCES)
def test_wall_clock_outside_core_clock_fails(tmp_path: Path, source: str) -> None:
    module = write(tmp_path, "srs/domain/planted.py", source)
    result = ruff(tmp_path, module)
    assert result.returncode == EXIT_FINDINGS, result.stdout
    assert "TID251" in result.stdout or "DTZ" in result.stdout, result.stdout


@pytest.mark.parametrize("source", BANNED_SOURCES[:2] + BANNED_SOURCES[6:8])
def test_core_clock_may_read_the_wall_clock(tmp_path: Path, source: str) -> None:
    # DTZ005 (datetime.now() without tz) is a separate rule; only TID251 is let off here.
    module = write(tmp_path, "srs/core/clock.py", source)
    result = ruff(tmp_path, module)
    assert "TID251" not in result.stdout, result.stdout


def test_monotonic_and_aware_time_are_clean(tmp_path: Path) -> None:
    source = (
        "import time\n"
        "from datetime import UTC, datetime\n\n"
        "STARTED_NS = time.monotonic_ns()\n"
        "EPOCH = datetime.fromtimestamp(0, tz=UTC)\n"
    )
    result = ruff(tmp_path, write(tmp_path, "srs/domain/clean.py", source))
    assert result.returncode == EXIT_CLEAN, result.stdout
