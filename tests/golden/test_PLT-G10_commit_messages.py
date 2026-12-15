"""The commit-msg hook enforces the machine-checkable commit rules (RULES R7.3, PLT-G10).

Ported from DATS_Samay_Scheduler/tests/scripts/test_check_commit_msg.py (RULES R1.6).

Accepts a Conventional subject (<= 72 chars) with a `Phase: Pnn` footer; rejects a missing or
mis-placed footer, a non-Conventional or over-long subject, and any AI co-author / attribution
line.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

pytestmark = pytest.mark.gate("PLT-G10")

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "check_commit_msg.py"
SCISSORS = "# ------------------------ >8 ------------------------"
HOOK_TIMEOUT_S = 30
SUBJECT_MAX = 72


def run_hook(
    tmp_path: Path, message: str, extra_env: dict[str, str] | None = None
) -> subprocess.CompletedProcess[str]:
    message_file = tmp_path / "COMMIT_EDITMSG"
    message_file.write_text(message, encoding="utf-8")
    argv = [sys.executable, "-I", str(SCRIPT), str(message_file)]
    return subprocess.run(  # noqa: S603 -- fixed argv
        argv,
        capture_output=True,
        text=True,
        check=False,
        timeout=HOOK_TIMEOUT_S,
        env={**os.environ, **(extra_env or {})},
    )


def git_config_env(key: str, value: str) -> dict[str, str]:
    """Environment that sets one git config key for the child process only."""
    return {"GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": key, "GIT_CONFIG_VALUE_0": value}


@pytest.mark.parametrize(
    "message",
    [
        "feat(api): add health\n\nPhase: P00\n",
        "feat(api): add health\n\nWhy it matters.\n\nPhase: P03a\nRefs: DEC-004\n",
        "fix(db): x\n\nRefs: P04-R1-F03\nPhase: P04\n",
        f"feat: x\n\nPhase: P00\n{SCISSORS}\ndiff --git a/x b/x\n",
        "feat: x\n\nPhase: P00\n# Please enter the commit message\n",
        "merge: P00 foundation\n\nPhase: P00\n",
        "feat(api)!: breaking change\n\nPhase: P07\n",
        "revert: undo x\n\nPhase: P02\n",
        "chore(deps.lock-file_1): bump\n\nPhase: P00\n",
        "feat: " + "x" * (SUBJECT_MAX - len("feat: ")) + "\n\nPhase: P00\n",
        "docs: x\n\nPhase: P00\n# Co-Authored-By: a comment line git removes\n",
    ],
)
def test_conventional_message_with_phase_footer_is_accepted(tmp_path: Path, message: str) -> None:
    assert run_hook(tmp_path, message).returncode == 0


@pytest.mark.parametrize(
    "message",
    [
        "feat(api): add health\n",
        "Phase: P00\n",
        "feat: x\n\nPhase: P00 in a body sentence\n",
        "feat: x\n\nPhase: P00\n\nRefs: DEC-004\n",
        "feat: x\n\nPhase: P0\n",
        "feat: x\n\nphase: p00\n",
        "feat: x\n\n# Phase: P00\n",
        f"feat: x\n\nRefs: DEC-004\n{SCISSORS}\n\nPhase: P00\n",
        "",
    ],
)
def test_message_without_phase_footer_is_rejected(tmp_path: Path, message: str) -> None:
    result = run_hook(tmp_path, message)
    assert result.returncode == 1
    assert "Phase" in result.stdout or message == ""


@pytest.mark.parametrize(
    "subject",
    [
        "Fixed stuff",
        "Merge branch 'phase/P00-foundation'",
        "Feat: capital type",
        "feature: unknown type",
        "feat add health",
        "feat:no space",
        "feat(Api): upper-case scope",
        "feat(): empty scope",
        "feat: ",
        "feat: " + "x" * (SUBJECT_MAX - len("feat: ") + 1),
    ],
)
def test_bad_subject_is_rejected(tmp_path: Path, subject: str) -> None:
    result = run_hook(tmp_path, f"{subject}\n\nPhase: P00\n")
    assert result.returncode == 1
    assert "subject" in result.stdout


@pytest.mark.parametrize(
    "trailer",
    [
        "Co-Authored-By: Claude <noreply@anthropic.com>",
        "co-authored-by: Someone <someone@example.com>",
        "CO-AUTHORED-BY: Someone",
        "Generated with Claude Code",
        "\U0001f916 Generated with [Claude Code](https://claude.com/claude-code)",
        "Made with an assistant",
        "-- made with AI",
        "Reviewed-on: noreply@anthropic.com",
        "Signed-off-by: Bot <NoReply@Anthropic.com>",
    ],
)
def test_ai_attribution_is_rejected_next_to_a_valid_footer(tmp_path: Path, trailer: str) -> None:
    result = run_hook(tmp_path, f"feat: x\n\nPhase: P00\n{trailer}\n")
    assert result.returncode == 1
    assert "attribution" in result.stdout


def test_ai_attribution_in_the_body_is_rejected(tmp_path: Path) -> None:
    result = run_hook(tmp_path, "feat: x\n\nGenerated with a tool.\n\nPhase: P00\n")
    assert result.returncode == 1
    assert "attribution" in result.stdout


def test_ordinary_words_are_not_attribution(tmp_path: Path) -> None:
    message = (
        "feat: x\n\nThe code is made with care and generated without co-authors.\n\nPhase: P00\n"
    )
    assert run_hook(tmp_path, message).returncode == 0


def test_every_problem_is_reported_at_once(tmp_path: Path) -> None:
    result = run_hook(tmp_path, "Oops\n\nCo-Authored-By: X <x@example.com>\n")
    assert result.returncode == 1
    assert result.stdout.count("commit-msg:") == 3


def test_custom_comment_char_is_honoured(tmp_path: Path) -> None:
    env = git_config_env("core.commentChar", ";")
    kept = run_hook(tmp_path, "feat: x\n\nPhase: P00\n; Co-Authored-By: removed by git\n", env)
    assert kept.returncode == 0
    # With ';' as the comment character a '#' line is ordinary text, so it is checked.
    hashed = run_hook(tmp_path, "feat: x\n\nPhase: P00\n# Co-Authored-By: kept\n", env)
    assert hashed.returncode == 1


def test_custom_comment_char_scissors(tmp_path: Path) -> None:
    env = git_config_env("core.commentChar", ";")
    scissors = "; ------------------------ >8 ------------------------"
    message = f"feat: x\n\nPhase: P00\n{scissors}\nCo-Authored-By: below the scissors\n"
    assert run_hook(tmp_path, message, env).returncode == 0


def test_invalid_comment_char_falls_back_to_hash(tmp_path: Path) -> None:
    env = git_config_env("core.commentChar", "auto")
    assert run_hook(tmp_path, "feat: x\n\nPhase: P00\n# comment\n", env).returncode == 0


def test_missing_argument_is_a_usage_error() -> None:
    argv = [sys.executable, "-I", str(SCRIPT)]
    result = subprocess.run(  # noqa: S603 -- fixed argv
        argv, capture_output=True, check=False, timeout=HOOK_TIMEOUT_S
    )
    assert result.returncode == 2
