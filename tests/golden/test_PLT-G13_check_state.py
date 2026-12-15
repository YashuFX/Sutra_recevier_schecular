"""PLT-G13: `check_state.py` validates STATE.md; the real file passes and each rule can fail.

Golden source: loop_dev_plan/golden_tests/GT_PLATFORM.md (PLT-G13): "`check_golden_index.py` ...
and `check_state.py` exit 0". STATE.md front matter must match its schema, be <= 60 lines, name
an existing `phase_file` and a `last_commit` that is a commit. Ported from
DATS_Samay_Scheduler/tests/golden/test_PLT-G19_loop_state.py and
tests/scripts/test_check_state.py (RULES R1.6).
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest
from scripts import check_state
from tests.golden.conftest import REPO_ROOT

pytestmark = pytest.mark.gate("PLT-G13")

SCRIPT = REPO_ROOT / "scripts" / "check_state.py"
REAL_PLAN = REPO_ROOT / "loop_dev_plan"
TIMEOUT_S = 25
MAX_LINES = 60
EXIT_OK, EXIT_PROBLEM = 0, 1
VALID = """---
phase: P00
phase_file: phases/P00_x.md
step: BUILD
round: 1
max_rounds: 3
fast: true
next_role: Developer
next_action: "BUILD slice S1, then REVIEW"
last_commit: {sha}
last_gate: none
blockers: []
open_questions: [Q-H2, DEC-026]
updated_utc: 2026-11-04T10:50Z
updated_by: Developer
---

# Current state
"""


def run_check(plan: Path) -> subprocess.CompletedProcess[str]:
    argv = [sys.executable, "-I", str(SCRIPT), "--plan", str(plan), "--repo", str(REPO_ROOT)]
    return subprocess.run(  # noqa: S603 -- fixed argv
        argv, capture_output=True, text=True, check=False, timeout=TIMEOUT_S
    )


def head_sha() -> str:
    result = subprocess.run(
        ["git", "rev-parse", "HEAD"],  # noqa: S607 -- git from PATH is the project tool
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=True,
        timeout=TIMEOUT_S,
    )
    return result.stdout.strip()


def write_plan(root: Path, state_text: str, *, phase_file: bool = True) -> Path:
    (root / "state").mkdir(parents=True)
    (root / "phases").mkdir()
    (root / "state" / "STATE.md").write_text(state_text, "utf-8")
    if phase_file:
        (root / "phases" / "P00_x.md").write_text("# P00\n", "utf-8")
    return root


def test_the_real_state_file_is_valid() -> None:
    result = run_check(REAL_PLAN)
    assert result.returncode == EXIT_OK, result.stdout


def test_the_real_state_file_is_within_the_line_limit() -> None:
    lines = (REAL_PLAN / "state" / "STATE.md").read_text("utf-8").splitlines()
    assert len(lines) <= MAX_LINES


def test_a_minimal_valid_state_passes(tmp_path: Path) -> None:
    result = run_check(write_plan(tmp_path, VALID.format(sha=head_sha())))
    assert result.returncode == EXIT_OK, result.stdout


def test_a_short_sha_and_a_dated_gate_result_pass(tmp_path: Path) -> None:
    text = VALID.format(sha=head_sha()[:7]).replace(
        "last_gate: none", "last_gate: GREEN 2026-12-15T05:00Z"
    )
    result = run_check(write_plan(tmp_path, text))
    assert result.returncode == EXIT_OK, result.stdout


def test_more_than_60_lines_fails(tmp_path: Path) -> None:
    long_body = VALID.format(sha=head_sha()) + "context\n" * MAX_LINES
    result = run_check(write_plan(tmp_path, long_body))
    assert result.returncode == EXIT_PROBLEM
    assert "limit is 60" in result.stdout


def test_a_last_commit_that_does_not_exist_fails(tmp_path: Path) -> None:
    result = run_check(write_plan(tmp_path, VALID.format(sha="deadbee")))
    assert result.returncode == EXIT_PROBLEM
    assert "last_commit deadbee is not a commit" in result.stdout


def test_a_phase_file_that_does_not_exist_fails(tmp_path: Path) -> None:
    plan = write_plan(tmp_path, VALID.format(sha=head_sha()), phase_file=False)
    result = run_check(plan)
    assert result.returncode == EXIT_PROBLEM
    assert "phase_file phases/P00_x.md does not exist" in result.stdout


@pytest.mark.parametrize(
    "step", ["PLAN", "BUILD", "REVIEW", "FIX", "GATE", "ARCH", "PHASE-CHECK", "BLOCKED", "DONE"]
)
def test_every_protocol_step_is_accepted(tmp_path: Path, step: str) -> None:
    text = VALID.format(sha=head_sha()).replace("step: BUILD", f"step: {step}")
    result = run_check(write_plan(tmp_path, text))
    assert result.returncode == EXIT_OK, result.stdout


@pytest.mark.parametrize(
    ("old", "new", "message"),
    [
        ("step: BUILD", "step: DANCE", "step must be one of"),
        ("next_role: Developer", "next_role: Robot", "next_role must be one of"),
        ("round: 1", "round: 4", "round 4 is above max_rounds 3"),
        ("last_gate: none", "last_gate: PASS", "last_gate must be none or GREEN|RED|PASS|FAIL"),
        ("updated_utc: 2026-11-04T10:50Z", "updated_utc: yesterday", "updated_utc must be"),
        ("blockers: []", "blockers: Q-H1", "blockers must be a list"),
        ("phase: P00", "phase: Phase0", "phase must be a phase id"),
        ("fast: true", "fast: maybe", "fast must be true or false"),
        ("updated_by: Developer\n", "", "missing field: updated_by"),
        ("updated_by: Developer\n", "updated_by: Developer\nextra: 1\n", "unknown field: extra"),
    ],
)
def test_a_schema_violation_fails(tmp_path: Path, old: str, new: str, message: str) -> None:
    text = VALID.format(sha=head_sha()).replace(old, new)
    result = run_check(write_plan(tmp_path, text))
    assert result.returncode == EXIT_PROBLEM
    assert message in result.stdout


def test_a_state_file_without_front_matter_fails(tmp_path: Path) -> None:
    result = run_check(write_plan(tmp_path, "# no front matter\n"))
    assert result.returncode == EXIT_PROBLEM
    assert "front matter" in result.stdout


def test_a_missing_plan_folder_fails(tmp_path: Path) -> None:
    result = run_check(tmp_path / "absent")
    assert result.returncode == EXIT_PROBLEM
    assert "not found" in result.stdout


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("BUILD", "BUILD"),
        ('"quoted: with colon"', "quoted: with colon"),
        ("'single'", "single"),
        ("[]", []),
        ("[A, B-1, 'C']", ["A", "B-1", "C"]),
        ("  padded  ", "padded"),
    ],
)
def test_parse_value(raw: str, expected: object) -> None:
    assert check_state.parse_value(raw) == expected


def test_front_matter_skips_blank_and_comment_lines() -> None:
    text = "---\n# note\n\nphase: P00\nstep: BUILD\n---\nbody: not parsed\n"
    assert check_state.front_matter(text) == {"phase": "P00", "step": "BUILD"}


@pytest.mark.parametrize(
    "text", ["", "phase: P00\n", "---\nphase: P00\n", "---\nnot a pair\n---\n"]
)
def test_front_matter_rejects_malformed_blocks(text: str) -> None:
    with pytest.raises(check_state.StateError):
        check_state.front_matter(text)


def test_option_needs_a_value() -> None:
    with pytest.raises(check_state.StateError):
        check_state.option(["--plan"], "--plan", Path())
    assert check_state.option([], "--plan", Path("x")) == Path("x")


@pytest.mark.parametrize(
    ("fields", "problems"),
    [
        ({"round": "0", "max_rounds": "3"}, []),
        ({"round": "3", "max_rounds": "3"}, []),
        ({"round": "4", "max_rounds": "3"}, ["round 4 is above max_rounds 3"]),
        ({"round": "-1", "max_rounds": "3"}, ["round must be a whole number >= 0"]),
        ({"round": "x", "max_rounds": "3"}, ["round must be a whole number >= 0"]),
        ({"round": "0", "max_rounds": "0"}, ["max_rounds must be a whole number >= 1"]),
    ],
)
def test_round_zero_is_allowed_but_max_rounds_is_not(
    fields: dict[str, str], problems: list[str]
) -> None:
    assert check_state.check_rounds(dict(fields)) == problems


@pytest.mark.parametrize("role", ["Developer", "Reviewer", "Architect", "User"])
def test_every_loop_role_is_an_allowed_next_role(role: str) -> None:
    assert check_state.check_values({"next_role": role}) == []


@pytest.mark.parametrize("role", ["Robot", "developer", "Design", ""])
def test_an_unknown_next_role_is_rejected(role: str) -> None:
    problems = check_state.check_values({"next_role": role})
    assert len(problems) == 1
    assert problems[0].startswith("next_role must be one of")
