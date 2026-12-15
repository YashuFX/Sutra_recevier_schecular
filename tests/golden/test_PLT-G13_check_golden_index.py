"""check_golden_index: INDEX required, every ID mapped, GATED phases need their tests (PLT-G13).

Ported from DATS_Samay_Scheduler/tests/scripts/test_check_golden_index.py (RULES R1.6).
`loop_dev_plan/` is gitignored, so a clean clone does not have it: the script must fail loudly
there, never pass with zero IDs.
"""

from __future__ import annotations

import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

pytestmark = pytest.mark.gate("PLT-G13")

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "check_golden_index.py"
TIMEOUT_S = 30
INDEX_HEAD = (
    "# Golden test INDEX\n\n## Map\n| Gate ID | Defined in | Gated in phase |\n|---|---|---|\n"
)


def run_script(*args: str) -> subprocess.CompletedProcess[str]:
    argv = [sys.executable, "-I", str(SCRIPT), *args]
    return subprocess.run(  # noqa: S603 -- fixed argv
        argv, capture_output=True, text=True, check=False, timeout=TIMEOUT_S
    )


def make_plan(
    root: Path,
    *,
    index_rows: str = "| PLT-G01 | `GT_X.md` | P00 |\n",
    gate_line: str = "- [ ] PLT-G01",
    status: str = "ACTIVE",
    golden_row: str = "| PLT-G01 | x |",
    with_index: bool = True,
) -> Path:
    (root / "golden_tests").mkdir(parents=True)
    (root / "phases").mkdir()
    (root / "golden_tests" / "GT_X.md").write_text(
        f"| ID | C |\n|---|---|\n{golden_row}\n", "utf-8"
    )
    if with_index:
        (root / "golden_tests" / "INDEX.md").write_text(INDEX_HEAD + index_rows, "utf-8")
    phase = f"# P00\n\n| Status | {status} |\n\n## Gate tests\n{gate_line}\n\n## ASSUMPTIONs\n"
    (root / "phases" / "P00_x.md").write_text(phase, "utf-8")
    return root


def write_test(tests: Path, gate_id: str, body: str) -> None:
    tests.mkdir(exist_ok=True)
    (tests / f"test_{gate_id}_demo.py").write_text(body, "utf-8")


def test_missing_plan_folder_fails_loudly(tmp_path: Path) -> None:
    result = run_script("--plan", str(tmp_path / "absent"))
    assert result.returncode == 1
    assert "not found" in result.stdout
    assert "0 golden ids" not in result.stdout


def test_empty_plan_folder_fails(tmp_path: Path) -> None:
    result = run_script("--plan", str(tmp_path))
    assert result.returncode == 1
    assert "not found" in result.stdout


def test_a_missing_index_fails(tmp_path: Path) -> None:
    plan = make_plan(tmp_path, with_index=False)
    result = run_script("--plan", str(plan))
    assert result.returncode == 1
    assert "INDEX.md not found" in result.stdout


def test_plan_without_golden_ids_fails(tmp_path: Path) -> None:
    plan = make_plan(tmp_path, golden_row="| nothing here |")
    result = run_script("--plan", str(plan))
    assert result.returncode == 1
    assert "no golden IDs" in result.stdout


def test_consistent_plan_passes(tmp_path: Path) -> None:
    result = run_script("--plan", str(make_plan(tmp_path)))
    assert result.returncode == 0, result.stdout
    assert "1 golden ids, 0 problem(s)" in result.stdout


def test_an_id_missing_from_the_index_fails(tmp_path: Path) -> None:
    plan = make_plan(tmp_path, index_rows="")
    result = run_script("--plan", str(plan))
    assert result.returncode == 1
    assert "PLT-G01 (GT_X.md) is not in INDEX.md" in result.stdout


def test_an_index_id_without_a_phase_or_a_golden_definition_fails(tmp_path: Path) -> None:
    rows = "| PLT-G01 | `GT_X.md` | later |\n| PLT-G09 | `GT_X.md` | P00 |\n"
    result = run_script("--plan", str(make_plan(tmp_path, index_rows=rows)))
    assert result.returncode == 1
    assert "INDEX phase 'later' is not Pnn" in result.stdout
    assert "PLT-G09: in INDEX.md but in no GT file" in result.stdout


def test_a_phase_file_listing_an_id_of_another_phase_fails(tmp_path: Path) -> None:
    plan = make_plan(tmp_path, index_rows="| PLT-G01 | `GT_X.md` | P03 |\n")
    result = run_script("--plan", str(plan))
    assert result.returncode == 1
    assert "P00: lists PLT-G01, INDEX maps it to P03" in result.stdout


def test_an_en_dash_range_in_a_phase_file_is_expanded(tmp_path: Path) -> None:
    plan = make_plan(
        tmp_path,
        index_rows="| PLT-G01 | `GT_X.md` | P00 |\n| PLT-G02 | `GT_X.md` | P00 |\n",
        golden_row="| PLT-G01 | x |\n| PLT-G02 | x |",
        gate_line="- [ ] PLT-G01\u2013PLT-G02 (GT_X.md)",
    )
    result = run_script("--plan", str(plan))
    assert result.returncode == 0, result.stdout


def test_a_gated_phase_needs_a_marked_test_for_every_id(tmp_path: Path) -> None:
    plan = make_plan(tmp_path / "plan", status="GATED")
    tests = tmp_path / "golden"
    missing = run_script("--plan", str(plan), "--tests", str(tests))
    assert missing.returncode == 1
    assert "P00 is GATED but PLT-G01 has no tests/golden/test_PLT-G01_*.py" in missing.stdout
    write_test(tests, "PLT-G01", "import pytest\n\npytestmark = pytest.mark.gate('PLT-G99')\n")
    unmarked = run_script("--plan", str(plan), "--tests", str(tests))
    assert unmarked.returncode == 1
    write_test(tests, "PLT-G01", "import pytest\n\npytestmark = pytest.mark.gate('PLT-G01')\n")
    present = run_script("--plan", str(plan), "--tests", str(tests))
    assert present.returncode == 0, present.stdout


def test_a_phase_that_is_not_gated_needs_no_tests(tmp_path: Path) -> None:
    plan = make_plan(tmp_path, status="IN PROGRESS")
    result = run_script("--plan", str(plan), "--tests", str(tmp_path / "none"))
    assert result.returncode == 0, result.stdout


def test_a_table_phase_that_disagrees_with_the_index_fails(tmp_path: Path) -> None:
    plan = make_plan(tmp_path, golden_row="| PLT-G01 | P05 | x |")
    (plan / "golden_tests" / "GT_X.md").write_text(
        "| ID | Phase | C |\n|---|---|---|\n| PLT-G01 | P05 | x |\n", "utf-8"
    )
    result = run_script("--plan", str(plan))
    assert result.returncode == 1
    assert "GT_X.md says P05, INDEX says P00" in result.stdout


def test_plan_argument_without_value_fails() -> None:
    result = run_script("--plan")
    assert result.returncode == 1
    assert "--plan needs a directory" in result.stdout


REAL_PLAN = Path(__file__).resolve().parents[2] / "loop_dev_plan"


def test_the_real_plan_maps_every_golden_id_to_a_phase() -> None:
    result = run_script("--plan", str(REAL_PLAN))
    assert result.returncode == 0, result.stdout


def test_p00_would_pass_once_it_is_gated(tmp_path: Path) -> None:
    """Every P00 gate ID has a marked test in tests/golden (P00 S4), so GATED does not fail."""
    plan = tmp_path / "plan"
    shutil.copytree(REAL_PLAN / "golden_tests", plan / "golden_tests")
    shutil.copytree(REAL_PLAN / "phases", plan / "phases")
    phase_file = plan / "phases" / "P00_foundation.md"
    text = phase_file.read_text("utf-8")
    gated = re.sub(
        r"^\| Status \| .*? \|$", "| Status | GATED |", text, count=1, flags=re.MULTILINE
    )
    assert gated != text
    phase_file.write_text(gated, "utf-8")
    result = run_script("--plan", str(plan))
    assert result.returncode == 0, result.stdout
