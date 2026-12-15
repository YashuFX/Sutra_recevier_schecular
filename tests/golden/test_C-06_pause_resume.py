"""C-06: pause and resume. Frames already sent stay; resume plans on the same T0.

Golden source: loop_dev_plan/golden_tests/GT_CORE.md (C-06): "pause at 10:06:00.050; resume at
10:06:30.020 -> frames 600, 601, 602 stay committed; the first empty frame = 603; on resume, the
next tick = 901, which plans frame 903, executing at 10:06:30.300 (1793873190300000); T0
unchanged = 1793873100000000". Common fixture: lead_frames 2.
"""

from __future__ import annotations

import pytest
from tests.golden.core_fixture import FRAME_US, LEAD_FRAMES, T0_US

from srs.domain.experiment.control import pause, resume
from srs.domain.time.grid import FrameGrid

pytestmark = pytest.mark.gate("C-06")

PAUSE_AT_US = 1_793_873_160_050_000  # 10:06:00.050
RESUME_AT_US = 1_793_873_190_020_000  # 10:06:30.020
FRAME_600_US = 1_793_873_160_000_000


@pytest.fixture
def grid() -> FrameGrid:
    return FrameGrid(t0_us=T0_US, frame_us=FRAME_US)


def test_pause_keeps_frames_600_to_602_and_leaves_603_empty(grid: FrameGrid) -> None:
    plan = pause(grid, LEAD_FRAMES, PAUSE_AT_US)
    assert grid.frame_of(PAUSE_AT_US) == 600
    assert (plan.last_sent_frame, plan.first_empty_frame) == (602, 603)
    assert plan.first_empty_frame == 603
    assert tuple(range(600, plan.first_empty_frame)) == (600, 601, 602)
    assert plan.t0_us == 1_793_873_100_000_000


def test_resume_plans_frame_903_from_tick_901(grid: FrameGrid) -> None:
    plan = resume(grid, LEAD_FRAMES, RESUME_AT_US)
    assert grid.frame_of(RESUME_AT_US) == 900
    assert plan.next_tick_frame == 901
    assert plan.planned_frame == 903
    assert plan.planned_start_us == 1_793_873_190_300_000
    assert plan.t0_us == 1_793_873_100_000_000


def test_t0_is_unchanged_by_pause_and_resume(grid: FrameGrid) -> None:
    pause(grid, LEAD_FRAMES, PAUSE_AT_US)
    resume(grid, LEAD_FRAMES, RESUME_AT_US)
    assert grid.t0_us == 1_793_873_100_000_000
    assert grid.start_of(600) == FRAME_600_US
    assert grid.start_of(903) == 1_793_873_190_300_000
