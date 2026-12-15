"""Check that every golden-test ID is mapped to a phase, and that GATED phases have their tests.

Ported from DATS_Samay_Scheduler/scripts/check_golden_index.py (RULES R1.6), reworked for srs:
the map is the hand-kept `golden_tests/INDEX.md`, which must exist.

Usage: python3 -I scripts/check_golden_index.py [--plan DIR] [--tests DIR]
Exit code 1, one line per problem, when:
- the plan folder (default `loop_dev_plan/`), its `golden_tests/`, `phases/` or `INDEX.md` is
  missing, or `golden_tests/` holds no gate ID. `loop_dev_plan/` is gitignored, so a clean clone
  does not have it: a missing folder is a failure, never a vacuous pass. The clean-clone gate
  copies it in (scripts/clean_clone_gate.sh);
- an ID in a `GT_*.md` file is not in INDEX with a phase (`Pnn`), or INDEX names an ID no GT
  file defines, or the GT file gives another phase than INDEX;
- a phase file's `## Gate tests` section lists an ID that INDEX maps to another phase;
- a phase whose Status is GATED has an ID with no `tests/golden/test_<ID>_*.py` that carries
  `@pytest.mark.gate("<ID>")`.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_PLAN = ROOT / "loop_dev_plan"
DEFAULT_TESTS = ROOT / "tests" / "golden"
ID_PATTERN = r"[A-Z][A-Z0-9]*-[A-Z]?\d+"  # DB-01, T1-01, C-01, PLT-G01
ROW_ID = re.compile(rf"^\| ({ID_PATTERN}) \|", re.MULTILINE)
INDEX_ROW = re.compile(rf"^\| ({ID_PATTERN}) \| `([^`]+)` \| (\S+) \|\s*$", re.MULTILINE)
PHASE_NAME = re.compile(r"^P\d{2}$")
EN_DASH = "–"  # noqa: RUF001 -- phase files write ranges with an en dash: PLT-G01-PLT-G14
PREFIX = r"[A-Z][A-Z0-9]*-[A-Z]?"
RANGE = re.compile(rf"({PREFIX})(\d+){EN_DASH}(?:{PREFIX})?(\d+)")
GATE_HEADING = "## Gate tests"
NEXT_HEADING = "## ASSUMPTIONs"
STATUS_ROW = re.compile(r"^\| Status \| (.*?) \|\s*$", re.MULTILINE)


class PlanError(Exception):
    """The plan folder or one of its required files is missing or empty."""


def require_plan(plan: Path) -> None:
    """Fail loudly when the plan folder or its golden, phase or INDEX files are absent."""
    for sub in ("golden_tests", "phases"):
        if not (plan / sub).is_dir():
            raise PlanError(f"{plan / sub} not found (loop_dev_plan/ is gitignored: copy it in)")
    if not (plan / "golden_tests" / "INDEX.md").is_file():
        raise PlanError(f"{plan / 'golden_tests' / 'INDEX.md'} not found: the INDEX is required")


def golden_ids(plan: Path) -> dict[str, tuple[str, str | None]]:
    """{gate id: (defining file name, the phase the GT table gives, or None)} in file order."""
    ids: dict[str, tuple[str, str | None]] = {}
    for path in sorted((plan / "golden_tests").glob("GT_*.md")):
        phase_column: int | None = None
        for line in path.read_text(encoding="utf-8").splitlines():
            cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
            if line.startswith("| ID |") and "Phase" in cells:
                phase_column = cells.index("Phase")
            match = ROW_ID.match(line)
            if match is None:
                continue
            phase = cells[phase_column] if phase_column is not None else None
            ids.setdefault(match.group(1), (path.name, phase))
    return ids


def index_map(plan: Path) -> dict[str, tuple[str, str]]:
    """{gate id: (defining file name, phase)} from INDEX.md."""
    text = (plan / "golden_tests" / "INDEX.md").read_text(encoding="utf-8")
    return {m.group(1): (m.group(2), m.group(3)) for m in INDEX_ROW.finditer(text)}


def expand(text: str) -> list[str]:
    """Every gate ID in a gate section, with `PLT-G01<en dash>PLT-G14` ranges expanded."""
    found = re.findall(ID_PATTERN, RANGE.sub("", text))
    for prefix, low, high in RANGE.findall(text):
        width = len(low)
        found += [f"{prefix}{n:0{width}d}" for n in range(int(low), int(high) + 1)]
    return found


def phase_files(plan: Path) -> dict[str, Path]:
    return {path.name.split("_", 1)[0]: path for path in sorted((plan / "phases").glob("P*.md"))}


def gate_section_ids(path: Path) -> list[str]:
    text = path.read_text(encoding="utf-8")
    if GATE_HEADING not in text:
        raise PlanError(f"{path.name}: no '{GATE_HEADING}' section")
    return expand(text.split(GATE_HEADING, 1)[1].split(NEXT_HEADING, 1)[0])


def is_gated(path: Path) -> bool:
    match = STATUS_ROW.search(path.read_text(encoding="utf-8"))
    return match is not None and match.group(1).strip().startswith("GATED")


def has_gate_test(tests: Path, gate_id: str) -> bool:
    marker = re.compile(rf"""mark\.gate\(\s*["']{re.escape(gate_id)}["']\s*\)""")
    return any(
        marker.search(path.read_text(encoding="utf-8"))
        for path in tests.glob(f"test_{gate_id}_*.py")
    )


def map_problems(
    ids: dict[str, tuple[str, str | None]], index: dict[str, tuple[str, str]]
) -> list[str]:
    problems: list[str] = []
    for gate_id, (file_name, table_phase) in ids.items():
        if gate_id not in index:
            problems.append(f"{gate_id} ({file_name}) is not in INDEX.md")
            continue
        phase = index[gate_id][1]
        if not PHASE_NAME.match(phase):
            problems.append(f"{gate_id}: INDEX phase {phase!r} is not Pnn")
        if table_phase is not None and table_phase != phase:
            problems.append(f"{gate_id}: {file_name} says {table_phase}, INDEX says {phase}")
    problems += [
        f"{gate_id}: in INDEX.md but in no GT file" for gate_id in index if gate_id not in ids
    ]
    return problems


def phase_problems(plan: Path, index: dict[str, tuple[str, str]], tests: Path) -> list[str]:
    problems: list[str] = []
    for phase, path in phase_files(plan).items():
        listed = gate_section_ids(path)
        problems += [
            f"{phase}: lists {gate_id}, INDEX maps it to {index[gate_id][1]}"
            for gate_id in listed
            if gate_id in index and index[gate_id][1] != phase
        ]
        problems += [f"{phase}: lists {i}, no GT file defines it" for i in listed if i not in index]
        if is_gated(path):
            owned = [gate_id for gate_id, (_, p) in index.items() if p == phase]
            problems += [
                f"{phase} is GATED but {gate_id} has no tests/golden/test_{gate_id}_*.py "
                f'with @pytest.mark.gate("{gate_id}")'
                for gate_id in owned
                if not has_gate_test(tests, gate_id)
            ]
    return problems


def option(argv: list[str], flag: str, default: Path) -> Path:
    if flag not in argv:
        return default
    position = argv.index(flag) + 1
    if position >= len(argv):
        raise PlanError(f"{flag} needs a directory")
    return Path(argv[position])


def main(argv: list[str]) -> int:
    try:
        plan, tests = option(argv, "--plan", DEFAULT_PLAN), option(argv, "--tests", DEFAULT_TESTS)
        require_plan(plan)
        ids, index = golden_ids(plan), index_map(plan)
        if not ids:
            raise PlanError(f"no golden IDs found under {plan / 'golden_tests'}")
        problems = map_problems(ids, index) + phase_problems(plan, index, tests)
    except PlanError as error:
        print(f"check_golden_index: {error}")
        return 1
    for problem in problems:
        print(f"check_golden_index: {problem}")
    print(f"check_golden_index: {len(ids)} golden ids, {len(problems)} problem(s)")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
