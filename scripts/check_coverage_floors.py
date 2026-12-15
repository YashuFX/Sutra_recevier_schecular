"""Per-area line coverage floors (PLT-G04, RULES R5.3, DEC-011).

Ported from DATS_Samay_Scheduler/scripts/check_coverage_floors.py (RULES R1.6), moved from
branch to line coverage because DEC-011 and the frozen PLT-G04 say "line coverage".

Usage: python3 -I scripts/check_coverage_floors.py [coverage.json]
Reads the report of `coverage json` / `pytest --cov-report=json` and exits 1, one line per
problem, when an area is below its floor. An area with no measured statements is skipped
(DEC-011: the floor applies once a package has executable code) unless it is `required`.
Coverage is covered_lines / num_statements, as coverage.py reports it.
"""

from __future__ import annotations

import json
import sys
from dataclasses import dataclass
from pathlib import Path

DEFAULT_REPORT = Path("coverage.json")


@dataclass(frozen=True)
class Area:
    name: str
    prefixes: tuple[str, ...]
    floor_pct: float
    required: bool = False


# Floors: DEC-011 / PLT-G04 (srs.domain >= 85 %, backend total >= 75 %). The console areas
# (>= 70 %, RULES R5.3) are measured by its own test runner when P12 adds code.
AREAS = (
    Area("srs.domain", ("backend/src/srs/domain/",), 85.0),
    Area("backend total", ("backend/src/srs/",), 75.0, required=True),
)


def area_totals(files: dict[str, dict[str, dict[str, int]]], area: Area) -> tuple[int, int]:
    """(covered, total) statements of every file under the area's prefixes."""
    covered = total = 0
    for name, entry in sorted(files.items()):
        if not name.startswith(area.prefixes):
            continue
        summary = entry["summary"]
        covered += summary["covered_lines"]
        total += summary["num_statements"]
    return covered, total


def check_areas(report: dict[str, object], areas: tuple[Area, ...] = AREAS) -> list[str]:
    files = report.get("files")
    if not isinstance(files, dict):
        return ["report has no 'files' table"]
    problems: list[str] = []
    for area in areas:
        covered, total = area_totals(files, area)
        if total == 0:
            if area.required:
                problems.append(f"{area.name}: no measured code but the area is required")
            continue
        percent = 100.0 * covered / total
        if percent < area.floor_pct:
            problems.append(f"{area.name}: line coverage {percent:.2f} % < {area.floor_pct} %")
    return problems


def main(argv: list[str]) -> int:
    path = Path(argv[0]) if argv else DEFAULT_REPORT
    try:
        report = json.loads(path.read_text("utf-8"))
    except (OSError, ValueError) as error:
        sys.stderr.write(f"cannot read coverage report {path}: {error}\n")
        return 1
    problems = check_areas(report)
    for line in problems:
        sys.stderr.write(line + "\n")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
