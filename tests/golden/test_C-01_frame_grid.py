"""C-01: frame grid. frame_of is a floor (also before T0); start_of = T0 + k * 100000.

Golden source: loop_dev_plan/golden_tests/GT_CORE.md (C-01). The property is checked for random
t in +-10^9 us, as the golden says.
"""

from __future__ import annotations

import pytest
from hypothesis import given
from hypothesis import strategies as st
from tests.golden.core_fixture import FIXTURE_ROWS, FRAME_US, T0_US, FixtureRow

from srs.domain.time.grid import FrameGrid

pytestmark = pytest.mark.gate("C-01")

PROPERTY_SPAN_US = 1_000_000_000


@pytest.fixture
def grid() -> FrameGrid:
    return FrameGrid(t0_us=T0_US, frame_us=FRAME_US)


@pytest.mark.parametrize("row", FIXTURE_ROWS, ids=lambda row: row.label)
def test_frame_of_matches_the_table(grid: FrameGrid, row: FixtureRow) -> None:
    assert grid.frame_of(row.t_us) == row.frame_k


@pytest.mark.parametrize("row", FIXTURE_ROWS, ids=lambda row: row.label)
def test_start_of_is_t0_plus_k_frames(grid: FrameGrid, row: FixtureRow) -> None:
    assert grid.start_of(row.frame_k) == T0_US + row.frame_k * 100000


@given(offset_us=st.integers(min_value=-PROPERTY_SPAN_US, max_value=PROPERTY_SPAN_US))
def test_start_of_frame_of_brackets_t(offset_us: int) -> None:
    grid = FrameGrid(t0_us=T0_US, frame_us=FRAME_US)
    t_us = T0_US + offset_us
    k = grid.frame_of(t_us)
    assert grid.start_of(k) <= t_us < grid.start_of(k + 1)
