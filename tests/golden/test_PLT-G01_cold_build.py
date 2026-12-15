"""PLT-G01: a cold `docker compose build` from a clean clone takes <= 6 min and labels GIT_SHA.

Golden source: loop_dev_plan/golden_tests/GT_PLATFORM.md (PLT-G01). The test clones the committed
HEAD into a temporary directory, builds every service image with `--no-cache` (no layer is
reused; BuildKit cache mounts and the pulled base images stay on the host, so the pulls are
not timed) and checks the `org.opencontainers.image.revision` label of every image the compose
file builds (DEC-014: srs-built images only; the pinned mysql / redis images cannot carry it).
It prints the measured time. System test: needs Docker and takes minutes.
"""

from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path

import pytest
from tests.golden.conftest import REPO_ROOT
from tests.stack_support import compose

pytestmark = [pytest.mark.gate("PLT-G01"), pytest.mark.system]

BUILD_BUDGET_S = 360  # GT_PLATFORM.md PLT-G01: <= 6 min
TIMEOUT_S = 60
LABEL = "org.opencontainers.image.revision"


def git(*args: str, cwd: Path) -> str:
    result = subprocess.run(  # noqa: S603 -- fixed argv
        ["git", *args],  # noqa: S607 -- git from PATH is the project tool
        cwd=cwd,
        capture_output=True,
        text=True,
        check=True,
        timeout=TIMEOUT_S,
    )
    return result.stdout.strip()


@pytest.mark.timeout(BUILD_BUDGET_S + 240)
def test_a_cold_build_from_a_clean_clone_is_within_budget_and_labelled(tmp_path: Path) -> None:
    full_sha = git("rev-parse", "HEAD", cwd=REPO_ROOT)
    clone = tmp_path / "clone"
    git("clone", "--quiet", "--no-hardlinks", str(REPO_ROOT), str(clone), cwd=tmp_path)
    git("checkout", "--quiet", "--detach", full_sha, cwd=clone)
    sha = git("rev-parse", "--short", "HEAD", cwd=clone)

    started = time.monotonic()
    built = compose(
        "--project-name", f"srs_gate_cold_{sha}", "build", "--no-cache",
        root=clone, timeout_s=BUILD_BUDGET_S + 120,
    )  # fmt: skip
    elapsed_s = time.monotonic() - started
    sys.stderr.write(
        f"PLT-G01: cold build of {sha} took {elapsed_s:.0f} s (budget {BUILD_BUDGET_S} s)\n"
    )
    assert built.returncode == 0, built.stdout[-2000:] + built.stderr[-2000:]
    assert elapsed_s <= BUILD_BUDGET_S, elapsed_s

    config = compose("--profile", "*", "config", "--format", "json", root=clone)
    services = json.loads(config.stdout)["services"]
    images = sorted({svc["image"] for svc in services.values() if "build" in svc})
    assert images, "the compose file builds no image"
    template = f'{{{{index .Config.Labels "{LABEL}"}}}}'
    for image in images:
        argv = ["docker", "image", "inspect", "--format", template, image]
        inspected = subprocess.run(  # noqa: S603 -- fixed argv
            argv, capture_output=True, text=True, check=False, timeout=TIMEOUT_S
        )
        assert inspected.stdout.strip() == sha, (image, inspected.stdout, inspected.stderr)
