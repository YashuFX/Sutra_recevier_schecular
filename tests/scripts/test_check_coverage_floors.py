"""check_coverage_floors: the domain floor applies once it has code; the backend total always."""

from __future__ import annotations

from scripts.check_coverage_floors import AREAS, check_areas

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
