"""C-04: send time = start of frame (k - lead).

Golden source: loop_dev_plan/golden_tests/GT_CORE.md (C-04).
"""

from __future__ import annotations

import pytest
from tests.golden.core_fixture import FRAME_US, T0_US

from srs.domain.time.grid import FrameGrid

pytestmark = pytest.mark.gate("C-04")


@pytest.mark.parametrize(
    ("frame_k", "lead_frames", "expected_us"),
    [
        (0, 2, 1_793_873_099_800_000),  # 10:04:59.800
        (0, 3, 1_793_873_099_700_000),  # 10:04:59.700
        (600, 2, 1_793_873_159_800_000),
    ],
)
def test_send_time(frame_k: int, lead_frames: int, expected_us: int) -> None:
    assert FrameGrid(T0_US, FRAME_US).send_time_us(frame_k, lead_frames) == expected_us
