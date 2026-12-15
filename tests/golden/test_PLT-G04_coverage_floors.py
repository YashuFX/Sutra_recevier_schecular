"""PLT-G04: line coverage >= 85 % on `srs.domain` (once it has code), >= 75 % on the backend.

Golden source: loop_dev_plan/golden_tests/GT_PLATFORM.md (PLT-G04), DEC-011. The coverage run
itself is `make gate-coverage` (pytest --cov over every non-system test, then
scripts/check_coverage_floors.py); these tests pin the floors and the way they are enforced.
Ported from DATS_Samay_Scheduler/tests/scripts/test_check_coverage_floors.py (RULES R1.6).
"""

from __future__ import annotations

import tomllib

import pytest
from scripts.check_coverage_floors import AREAS, check_areas
from tests.golden.conftest import REPO_ROOT

pytestmark = pytest.mark.gate("PLT-G04")

DOMAIN = "backend/src/srs/domain/x.py"
CORE = "backend/src/srs/core/y.py"
NO_BACKEND = "backend total: no measured code but the area is required"


def report(**covered_of_total: tuple[int, int]) -> dict[str, object]:
    """A coverage.json with one file per entry: `domain=(84, 100)`, `core=(98, 100)`."""
    paths = {"domain": DOMAIN, "core": CORE}
    return {
        "files": {
            paths[key]: {"summary": {"covered_lines": covered, "num_statements": total}}
            for key, (covered, total) in covered_of_total.items()
        }
    }


def test_the_floors_are_the_ones_of_dec_011() -> None:
    assert {a.name: a.floor_pct for a in AREAS} == {"srs.domain": 85.0, "backend total": 75.0}


def test_an_empty_domain_is_skipped_and_a_good_backend_passes() -> None:
    assert check_areas(report(core=(98, 100))) == []


def test_a_missing_backend_is_a_problem() -> None:
    assert check_areas({"files": {}}) == [NO_BACKEND]


def test_the_domain_below_85_percent_fails() -> None:
    assert check_areas(report(domain=(84, 100), core=(100, 100))) == [
        "srs.domain: line coverage 84.00 % < 85.0 %"
    ]
    assert check_areas(report(domain=(85, 100), core=(100, 100))) == []


def test_a_backend_total_below_75_percent_fails() -> None:
    assert check_areas(report(core=(74, 100))) == ["backend total: line coverage 74.00 % < 75.0 %"]


def test_a_report_without_files_is_rejected() -> None:
    assert check_areas({}) == ["report has no 'files' table"]


def test_pytest_enforces_the_backend_floor_in_its_own_configuration() -> None:
    config = tomllib.loads((REPO_ROOT / "pyproject.toml").read_text("utf-8"))
    assert config["tool"]["coverage"]["report"]["fail_under"] == 75


def test_the_full_gate_runs_the_coverage_run_and_the_floor_check() -> None:
    text = (REPO_ROOT / "Makefile").read_text("utf-8")
    recipe = text.split("gate-coverage:", 1)[1].split("\n\n", 1)[0]
    assert "pytest" in recipe
    assert "--cov" in recipe
    assert "check_coverage_floors.py coverage.json" in recipe
