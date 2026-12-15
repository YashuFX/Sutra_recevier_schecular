"""PLT-G14: `scripts/clean_clone_gate.sh` passes in project `srs_gate_<sha>` on the system ports.

Golden source: loop_dev_plan/golden_tests/GT_PLATFORM.md (PLT-G14): "passes with project
`srs_gate_<sha>` on the system ports and removes **only** that project's volumes". The static
tests (no Docker) pin the safety properties of the script text; the `system` test runs it for
real on the committed HEAD and compares the volumes of the other projects before and after.
Static tests ported from DATS_Samay_Scheduler/tests/scripts/test_clean_clone_gate.py (R1.6).
"""

from __future__ import annotations

import re
import subprocess

import pytest
from tests.golden.conftest import REPO_ROOT
from tests.stack_support import head_sha

pytestmark = pytest.mark.gate("PLT-G14")

SCRIPT = REPO_ROOT / "scripts" / "clean_clone_gate.sh"
TIMEOUT_S = 25
GATE_TIMEOUT_S = 1500  # bootstrap + the whole `make gate` in the clone, with image builds
EXEC_BITS = 0o111


def bash(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(  # noqa: S603 -- fixed argv
        ["bash", *args],  # noqa: S607 -- bash from PATH
        capture_output=True,
        text=True,
        check=False,
        timeout=TIMEOUT_S,
    )


def code_lines() -> str:
    """The script without comment-only lines."""
    lines = SCRIPT.read_text("utf-8").splitlines()
    return "\n".join(line for line in lines if not line.lstrip().startswith("#"))


def test_the_script_is_executable_and_parses() -> None:
    assert SCRIPT.stat().st_mode & EXEC_BITS
    assert bash("-n", str(SCRIPT)).returncode == 0


def test_help_describes_the_isolation() -> None:
    result = bash(str(SCRIPT), "--help")
    assert result.returncode == 0
    for phrase in ("loop_dev_plan", "58306 / 58307 / 58379 / 29080", "THAT project only"):
        assert phrase in result.stdout, phrase


def test_an_unknown_argument_is_refused_before_anything_happens() -> None:
    result = bash(str(SCRIPT), "--no-such-flag")
    assert result.returncode == 1
    assert "unknown argument" in result.stderr


def test_the_script_copies_the_plan_and_runs_bootstrap_then_gate() -> None:
    text = SCRIPT.read_text("utf-8")
    assert 'cp -a "$ROOT/loop_dev_plan" "$clone/loop_dev_plan"' in text
    assert text.index("make bootstrap") < text.index("make gate")


def test_the_script_only_tears_down_its_own_project() -> None:
    text = code_lines()
    assert "PROJECT_PREFIX=srs_gate_" in text
    assert "PROTECTED_PROJECTS=(srs srs_sys)" in text
    assert '[[ $1 == "$PROJECT_PREFIX"* ]] || return 1' in text
    # `down` is the only destructive docker command and goes through the project-scoped helper
    assert len(re.findall(r"\bdown\b --volumes", text)) == 1
    assert "compose_in_clone --profile '*' down --volumes" in text
    assert 'if [ -n "$project" ] && is_own_project "$project"' in text
    assert not re.search(r"docker (volume|container|system|network) (rm|prune)", text)
    assert "network_mode" not in text


def test_the_gate_uses_the_system_ports_and_never_the_dev_ports() -> None:
    text = SCRIPT.read_text("utf-8")
    assert "DB_PORT=58306 DB_TEST_PORT=58307 REDIS_PORT=58379 API_PORT=29080" in text
    for dev_port in ("57306", "57307", "57379", "28080"):
        assert not re.search(rf"=\s*{dev_port}\b", text), dev_port


def own_volumes() -> set[str]:
    listed = subprocess.run(
        ["docker", "volume", "ls", "--quiet"],  # noqa: S607 -- docker from PATH
        capture_output=True,
        text=True,
        check=True,
        timeout=TIMEOUT_S,
    )
    return {name for name in listed.stdout.split() if name.startswith("srs")}


def project_leftovers(project: str) -> str:
    label = f"label=com.docker.compose.project={project}"
    out = []
    for kind in (["ps", "-aq"], ["volume", "ls", "-q"], ["network", "ls", "-q"]):
        result = subprocess.run(  # noqa: S603 -- fixed argv
            ["docker", *kind, "--filter", label],  # noqa: S607 -- docker from PATH
            capture_output=True,
            text=True,
            check=True,
            timeout=TIMEOUT_S,
        )
        out.append(result.stdout.strip())
    return "".join(out)


@pytest.mark.system
@pytest.mark.timeout(GATE_TIMEOUT_S + 60)
def test_the_clean_clone_gate_passes_and_removes_only_its_own_project() -> None:
    project = f"srs_gate_{head_sha()}"
    before = own_volumes()
    result = subprocess.run(  # noqa: S603 -- fixed argv
        [str(SCRIPT)],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
        timeout=GATE_TIMEOUT_S,
    )
    tail = "\n".join(result.stdout.splitlines()[-25:]) + result.stderr[-2000:]
    assert result.returncode == 0, tail
    assert f"clean_clone_gate: PASS for {project}" in result.stdout, tail
    assert f"no container, volume or network left in project {project}" in result.stdout
    assert project_leftovers(project) == ""
    assert own_volumes() == before  # the dev volumes (srs_*) and srs_sys are untouched
