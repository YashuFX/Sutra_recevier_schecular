"""PLT-G15: migrations go up, down one and up again, and `alembic check` reports no drift.

Golden source: loop_dev_plan/golden_tests/GT_PLATFORM.md (PLT-G15): "up -> down -1 -> up is
clean; `alembic check` reports no drift". Runs the real Alembic against the throwaway MySQL
`db-test` (RULES R5.4); start it with `make test-up`. P06 adds the tables and re-uses this test.
"""

from __future__ import annotations

import pytest
from tests.db_support import AlembicRunner, stored_revisions

pytestmark = [pytest.mark.gate("PLT-G15"), pytest.mark.integration]

BASELINE = "0001"


def _ok(alembic: AlembicRunner, *args: str) -> str:
    result = alembic(*args)
    assert result.returncode == 0, f"alembic {args}: {result.stdout}{result.stderr}"
    return result.stdout + result.stderr


def test_up_down_one_up_is_clean_and_drift_free(alembic: AlembicRunner, db_test: str) -> None:
    _ok(alembic, "upgrade", "head")
    assert stored_revisions(db_test) == [BASELINE]
    _ok(alembic, "downgrade", "-1")
    assert stored_revisions(db_test) == []
    _ok(alembic, "upgrade", "head")
    assert stored_revisions(db_test) == [BASELINE]
    assert "No new upgrade operations detected" in _ok(alembic, "check")


def test_there_is_exactly_one_head_and_a_second_upgrade_changes_nothing(
    alembic: AlembicRunner, db_test: str
) -> None:
    assert _ok(alembic, "heads").count("(head)") == 1
    _ok(alembic, "upgrade", "head")
    _ok(alembic, "upgrade", "head")
    assert stored_revisions(db_test) == [BASELINE]
