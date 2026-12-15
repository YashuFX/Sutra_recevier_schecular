"""C-03: MET = t - T0 for every row of the common fixture; negative before T0.

Golden source: loop_dev_plan/golden_tests/GT_CORE.md (C-03).
"""

from __future__ import annotations

import pytest
from tests.golden.core_fixture import FIXTURE_ROWS, FRAME_US, T0_US, FixtureRow

from srs.domain.time.grid import FrameGrid

pytestmark = pytest.mark.gate("C-03")


@pytest.mark.parametrize("row", FIXTURE_ROWS, ids=lambda row: row.label)
def test_met_matches_the_table(row: FixtureRow) -> None:
    assert FrameGrid(T0_US, FRAME_US).met_us(row.t_us) == row.met_us


def test_met_is_negative_before_t0_and_not_before_it() -> None:
    grid = FrameGrid(T0_US, FRAME_US)
    before = [row for row in FIXTURE_ROWS if row.t_us < T0_US]
    assert before
    assert all(grid.met_us(row.t_us) < 0 for row in before)
    assert all(grid.met_us(row.t_us) >= 0 for row in FIXTURE_ROWS if row.t_us >= T0_US)
