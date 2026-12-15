"""C-07: stop. Sent frames from at_us on are cancelled; MET freezes; T0 is unchanged.

Golden source: loop_dev_plan/golden_tests/GT_CORE.md (C-07): "stop at_us = 10:07:00.000, requested
at 10:06:59.950 -> LOOK_CANCEL for frames 1200 and 1201 (already sent); no frame >= 1200 executes;
MET freezes at 120000000; T0 unchanged". Common fixture: lead_frames 2.
"""

from __future__ import annotations

import pytest
from tests.golden.core_fixture import FRAME_US, LEAD_FRAMES, T0_US

from srs.domain.experiment.control import stop
from srs.domain.time.grid import FrameGrid

pytestmark = pytest.mark.gate("C-07")

STOP_AT_US = 1_793_873_220_000_000  # 10:07:00.000
REQUESTED_AT_US = 1_793_873_219_950_000  # 10:06:59.950


@pytest.fixture
def grid() -> FrameGrid:
    return FrameGrid(t0_us=T0_US, frame_us=FRAME_US)


def test_stop_cancels_frames_1200_and_1201(grid: FrameGrid) -> None:
    plan = stop(grid, LEAD_FRAMES, STOP_AT_US, REQUESTED_AT_US)
    assert plan.cancel_frames == (1200, 1201)


def test_no_frame_from_1200_executes(grid: FrameGrid) -> None:
    plan = stop(grid, LEAD_FRAMES, STOP_AT_US, REQUESTED_AT_US)
    assert plan.first_stopped_frame == 1200
    assert grid.start_of(plan.first_stopped_frame) == STOP_AT_US


def test_met_freezes_at_120000000_and_t0_is_unchanged(grid: FrameGrid) -> None:
    plan = stop(grid, LEAD_FRAMES, STOP_AT_US, REQUESTED_AT_US)
    assert plan.met_frozen_us == 120_000_000
    assert plan.t0_us == 1_793_873_100_000_000
    assert grid.t0_us == 1_793_873_100_000_000
