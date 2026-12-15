"""Commit-msg hook: the commit rules of RULES R7.3 that a machine can check (PLT-G10).

Ported from DATS_Samay_Scheduler/scripts/check_commit_msg.py (RULES R1.6).

1. The subject is Conventional (`type(scope)!: text`, lower-case type from a fixed list,
   `merge:` included for the Architect's merge commits) and at most 72 characters.
2. No AI co-author or attribution line (`Co-Authored-By:`, `Generated with ...`,
   `Made with ...`, anything naming `noreply@anthropic.com`): user rule of 2026-11-04.
3. A `Phase: Pnn` footer sits in the last paragraph of the message (the trailer block), next
   to the other footers, for example:

    feat(api): add /health/live

    Phase: P00
    Refs: DEC-019

Usage (pre-commit, stage commit-msg): python3 -I scripts/check_commit_msg.py <message-file>
Exit code 0 = message accepted, 1 = message rejected (reasons printed), 2 = bad usage.
The comment character is read from git's `core.commentChar` (default `#`).
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

PHASE_FOOTER = re.compile(r"^Phase: P\d{2}[a-z]?$")
SUBJECT = re.compile(
    r"^(feat|fix|docs|test|build|chore|ci|refactor|perf|style|revert|merge)"
    r"(\([a-z0-9._-]+\))?!?: .+"
)
# `\W*` lets an emoji, a dash or a bullet precede the words ("-- Generated with ...").
AI_ATTRIBUTION = re.compile(r"^\W*(co-authored-by|generated with|made with)\b", re.IGNORECASE)
AI_ADDRESS = "noreply@anthropic.com"
MAX_SUBJECT_CHARS = 72
DEFAULT_COMMENT_CHAR = "#"
SCISSORS_TAIL = " ------------------------ >8 ------------------------"
GIT_TIMEOUT_S = 10
MIN_PARAGRAPHS = 2  # the subject, then the trailer block
EXIT_OK, EXIT_REJECTED, EXIT_USAGE = 0, 1, 2


def comment_char() -> str:
    """git's `core.commentChar` when it is a single character, else the default `#`."""
    try:
        result = subprocess.run(
            ["git", "config", "--get", "core.commentChar"],  # noqa: S607 -- git from PATH
            capture_output=True,
            text=True,
            check=False,
            timeout=GIT_TIMEOUT_S,
        )
    except (OSError, subprocess.TimeoutExpired):
        return DEFAULT_COMMENT_CHAR
    value = result.stdout.strip()
    return value if result.returncode == 0 and len(value) == 1 else DEFAULT_COMMENT_CHAR


def message_lines(text: str, comment: str = DEFAULT_COMMENT_CHAR) -> list[str]:
    """Return the lines git keeps: comment lines and everything below the scissors go."""
    kept: list[str] = []
    for line in text.splitlines():
        if line.startswith(comment + SCISSORS_TAIL):
            break
        if not line.startswith(comment):
            kept.append(line.rstrip())
    return kept


def paragraphs(lines: list[str]) -> list[list[str]]:
    """Split lines into paragraphs separated by blank lines."""
    found: list[list[str]] = []
    current: list[str] = []
    for line in lines:
        if line:
            current.append(line)
        elif current:
            found.append(current)
            current = []
    if current:
        found.append(current)
    return found


def subject_problem(lines: list[str]) -> str | None:
    """Why the subject (first non-blank line) is not acceptable, or None."""
    subject = next((line for line in lines if line), "")
    if not SUBJECT.match(subject):
        return f"subject is not Conventional (`type(scope): text`): {subject!r}"
    if len(subject) > MAX_SUBJECT_CHARS:
        return f"subject is {len(subject)} characters, the limit is {MAX_SUBJECT_CHARS}"
    return None


def attribution_problems(lines: list[str]) -> list[str]:
    """One message per AI co-author / attribution line (user rule, RULES R7.3)."""
    return [
        f"AI co-author or attribution line is not allowed: {line!r}"
        for line in lines
        if AI_ATTRIBUTION.match(line) or AI_ADDRESS in line.lower()
    ]


def has_phase_footer(text: str, comment: str = DEFAULT_COMMENT_CHAR) -> bool:
    """True when the trailer block (last paragraph, never the subject) has a Phase footer."""
    blocks = paragraphs(message_lines(text, comment))
    if len(blocks) < MIN_PARAGRAPHS:
        return False
    return any(PHASE_FOOTER.match(line) for line in blocks[-1])


def problems(text: str, comment: str = DEFAULT_COMMENT_CHAR) -> list[str]:
    """Every reason the message is rejected; empty when it is acceptable."""
    lines = message_lines(text, comment)
    found = [reason for reason in [subject_problem(lines)] if reason]
    found += attribution_problems(lines)
    if not has_phase_footer(text, comment):
        found.append("missing `Phase: Pnn` footer in the last paragraph")
    return found


def main(argv: list[str]) -> int:
    if len(argv) != 1:
        print("usage: check_commit_msg.py <commit-message-file>")
        return EXIT_USAGE
    text = Path(argv[0]).read_text(encoding="utf-8")
    reasons = problems(text, comment_char())
    if not reasons:
        return EXIT_OK
    for reason in reasons:
        print(f"commit-msg: {reason} (RULES R7.3)")
    print("Example:\n\n    feat(api): add /health/live\n\n    Phase: P00\n    Refs: DEC-004\n")
    return EXIT_REJECTED


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
