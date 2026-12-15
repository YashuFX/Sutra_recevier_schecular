"""Validate loop_dev_plan/state/STATE.md (PLT-G13, PROTOCOL section 8).

Ported from DATS_Samay_Scheduler/scripts/check_state.py (RULES R1.6), reworked for srs.

Usage: python3 -I scripts/check_state.py [--plan DIR] [--repo DIR]
Exit code 1 and one line per problem when STATE.md:
  - is longer than 60 lines,
  - has a front matter that does not match the schema (fields, types, allowed values),
  - names a `phase_file` that does not exist under the plan folder,
  - names a `last_commit` that is not a commit in the repository.

The plan folder is gitignored, so a missing folder is a failure, never a vacuous pass
(see check_golden_index.py); scripts/clean_clone_gate.sh copies it into the clone.
The front matter is flat `key: value` YAML, parsed here so the script needs only the stdlib.
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_PLAN = REPO_ROOT / "loop_dev_plan"
STATE_PATH = Path("state") / "STATE.md"
MAX_LINES = (
    60  # PLT-G13, PROTOCOL section 8; the body is context only, history lives in git and reviews/
)
GIT_TIMEOUT_S = 30
FRONT_MATTER_FENCE = "---"
QUOTES = "\"'"
MIN_QUOTED_LEN = 2  # an opening and a closing quote

# PROTOCOL section 3; PHASE-CHECK follows ARCH (section 6a), DONE ends the loop.
STEPS = frozenset(
    {"PLAN", "BUILD", "REVIEW", "FIX", "GATE", "ARCH", "PHASE-CHECK", "BLOCKED", "DONE"}
)
# PROTOCOL section 1; "User" is the escalation target (PROTOCOL section 7).
# Designer and Design reviewer exist for P12 only.
ROLES = frozenset(
    {
        "Developer",
        "Reviewer",
        "Physics reviewer",
        "Architect",
        "Designer",
        "Design reviewer",
        "User",
    }
)
REQUIRED = (
    "phase", "phase_file", "step", "round", "max_rounds", "next_role", "next_action",
    "last_commit", "last_gate", "blockers", "open_questions", "updated_utc", "updated_by",
)  # fmt: skip
OPTIONAL = ("fast",)  # PROTOCOL: `fast: true` lets a phase skip slice review checkpoints
BOOLEANS = frozenset({"true", "false"})
PHASE = re.compile(r"^P\d{2}[a-z]?$")
SHA = re.compile(r"^[0-9a-f]{7,40}$")
UTC_MINUTE = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}Z")
# `none` until a gate ran; then the result and the UTC minute. The Developer writes GREEN / RED
# (its own gate run); only the Reviewer writes PASS / FAIL.
LAST_GATE_HELP = "none or GREEN|RED|PASS|FAIL <UTC>"
LAST_GATE = re.compile(rf"^(none|NONE|(PASS|FAIL|GREEN|RED) {UTC_MINUTE.pattern})$")
ISSUE_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
KEY_VALUE = re.compile(r"^([a-z_]+):\s*(.*)$")

Value = str | list[str]


class StateError(Exception):
    """STATE.md cannot be read or its front matter cannot be parsed."""


def unquote(raw: str) -> str:
    text = raw.strip()
    if len(text) >= MIN_QUOTED_LEN and text[0] == text[-1] and text[0] in QUOTES:
        return text[1:-1]
    return text


def parse_value(raw: str) -> Value:
    text = raw.strip()
    if text.startswith("[") and text.endswith("]"):
        inner = text[1:-1].strip()
        return [unquote(item) for item in inner.split(",")] if inner else []
    return unquote(text)


def front_matter(text: str) -> dict[str, Value]:
    """Parse the block between the first two `---` lines."""
    lines = text.splitlines()
    if not lines or lines[0].strip() != FRONT_MATTER_FENCE:
        raise StateError("STATE.md does not start with a '---' front matter")
    fields: dict[str, Value] = {}
    for line in lines[1:]:
        if line.strip() == FRONT_MATTER_FENCE:
            return fields
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        match = KEY_VALUE.match(line)
        if match is None:
            raise StateError(f"front matter line is not 'key: value': {line!r}")
        fields[match.group(1)] = parse_value(match.group(2))
    raise StateError("front matter is not closed by a second '---'")


def commit_exists(repo: Path, sha: str) -> bool:
    argv = ["git", "-C", str(repo), "cat-file", "-e", f"{sha}^{{commit}}"]
    try:
        result = subprocess.run(  # noqa: S603 -- fixed argv, sha is matched by SHA first
            argv, capture_output=True, check=False, timeout=GIT_TIMEOUT_S
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    return result.returncode == 0


def scalar(fields: dict[str, Value], key: str) -> str | None:
    value = fields.get(key)
    return value if isinstance(value, str) else None


def check_names(fields: dict[str, Value]) -> list[str]:
    """Required keys, no unknown keys, and the types of the list fields."""
    problems = [f"missing field: {key}" for key in REQUIRED if key not in fields]
    problems += [
        f"unknown field: {key}" for key in fields if key not in REQUIRED and key not in OPTIONAL
    ]
    for key in ("blockers", "open_questions"):
        value = fields.get(key)
        if value is None:
            continue
        if not isinstance(value, list):
            problems.append(f"{key} must be a list like [Q-H1, DEC-026]")
        else:
            bad = [item for item in value if not ISSUE_ID.match(item)]
            problems += [f"{key}: {item!r} is not an ID" for item in bad]
    return problems


def check_values(fields: dict[str, Value]) -> list[str]:
    """Allowed values of the scalar fields."""
    rules: list[tuple[str, bool, str]] = [
        ("phase", _matches(PHASE, scalar(fields, "phase")), "a phase id like P00 or P03a"),
        ("step", scalar(fields, "step") in STEPS, "one of " + " ".join(sorted(STEPS))),
        ("next_role", scalar(fields, "next_role") in ROLES, "one of " + ", ".join(sorted(ROLES))),
        ("last_commit", _matches(SHA, scalar(fields, "last_commit")), "a short or full git sha"),
        ("last_gate", _matches(LAST_GATE, scalar(fields, "last_gate")), LAST_GATE_HELP),
        ("updated_utc", _matches(UTC_MINUTE, scalar(fields, "updated_utc"), fullmatch=True),
         "a UTC time like 2026-11-04T10:50Z"),
        ("next_action", bool(scalar(fields, "next_action")), "one non-empty sentence"),
        ("updated_by", bool(scalar(fields, "updated_by")), "a non-empty role name"),
        ("fast", scalar(fields, "fast") in BOOLEANS, "true or false"),
    ]  # fmt: skip
    return [f"{key} must be {expected}" for key, ok, expected in rules if key in fields and not ok]


def _matches(pattern: re.Pattern[str], value: str | None, *, fullmatch: bool = False) -> bool:
    if value is None:
        return False
    return (pattern.fullmatch(value) if fullmatch else pattern.match(value)) is not None


# A new phase starts at round 0 (PROTOCOL section 6/8); max_rounds stays >= 1.
MIN_ROUND = 0
MIN_MAX_ROUNDS = 1


def check_rounds(fields: dict[str, Value]) -> list[str]:
    numbers: dict[str, int] = {}
    problems: list[str] = []
    for key in ("round", "max_rounds"):
        text = scalar(fields, key)
        if text is None:
            continue
        floor = MIN_ROUND if key == "round" else MIN_MAX_ROUNDS
        if text.isdigit() and int(text) >= floor:
            numbers[key] = int(text)
        else:
            problems.append(f"{key} must be a whole number >= {floor}")
    if len(numbers) == len(("round", "max_rounds")) and numbers["round"] > numbers["max_rounds"]:
        problems.append(f"round {numbers['round']} is above max_rounds {numbers['max_rounds']}")
    return problems


def check_references(fields: dict[str, Value], plan: Path, repo: Path) -> list[str]:
    """`phase_file` and `last_commit` must point at something that exists."""
    problems: list[str] = []
    phase_file = scalar(fields, "phase_file")
    phase = scalar(fields, "phase")
    if phase_file is not None:
        if not (plan / phase_file).is_file():
            problems.append(f"phase_file {phase_file} does not exist under {plan}")
        elif phase is not None and not Path(phase_file).name.startswith(f"{phase}_"):
            problems.append(f"phase_file {phase_file} does not belong to phase {phase}")
    sha = scalar(fields, "last_commit")
    if sha is not None and SHA.match(sha) and not commit_exists(repo, sha):
        problems.append(f"last_commit {sha} is not a commit in {repo}")
    return problems


def validate(plan: Path, repo: Path) -> list[str]:
    """Return every problem found in `plan`/state/STATE.md (empty list = valid)."""
    path = plan / STATE_PATH
    if not path.is_file():
        raise StateError(f"{path} not found (loop_dev_plan/ is gitignored: copy it in)")
    text = path.read_text(encoding="utf-8")
    problems: list[str] = []
    line_count = len(text.splitlines())
    if line_count > MAX_LINES:
        problems.append(f"STATE.md has {line_count} lines, the limit is {MAX_LINES}")
    fields = front_matter(text)
    return [
        *problems,
        *check_names(fields),
        *check_values(fields),
        *check_rounds(fields),
        *check_references(fields, plan, repo),
    ]


def option(argv: list[str], flag: str, default: Path) -> Path:
    if flag not in argv:
        return default
    position = argv.index(flag) + 1
    if position >= len(argv):
        raise StateError(f"{flag} needs a directory")
    return Path(argv[position])


def main(argv: list[str]) -> int:
    try:
        plan = option(argv, "--plan", DEFAULT_PLAN)
        repo = option(argv, "--repo", REPO_ROOT)
        problems = validate(plan, repo)
    except StateError as error:
        print(f"check_state: {error}")
        return 1
    for problem in problems:
        print(f"check_state: {problem}")
    if not problems:
        print("check_state: STATE.md is valid")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
