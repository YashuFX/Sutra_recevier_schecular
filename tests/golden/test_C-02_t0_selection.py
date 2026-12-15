"""C-02: T0 selection for NOW, NEXT_MINUTE and UTC (a-f).

Golden source: loop_dev_plan/golden_tests/GT_CORE.md (C-02); fixture arm_lead = 500000 us,
frame_us = 100000. The reason codes of (e) and (f) are the P00 PHASE-CHECK N1 refinement.
"""

from __future__ import annotations

import pytest
from tests.golden.core_fixture import ARM_LEAD_US, FRAME_US, T0_US, T_1004_00_800, T_1004_59_700

from srs.domain.time.errors import T0Invalid, T0Reason
from srs.domain.time.t0 import T0Mode, choose_t0

pytestmark = pytest.mark.gate("C-02")

NOW_1004_00_833 = 1_793_873_040_833_000
UTC_1005_00_050 = 1_793_873_100_050_000
UTC_1004_01_000 = 1_793_873_041_000_000


def pick(mode: T0Mode, now_us: int, requested_utc_us: int | None = None) -> int:
    return choose_t0(mode, now_us, ARM_LEAD_US, FRAME_US, requested_utc_us)


def test_a_now_rounds_up_to_the_grid() -> None:
    assert pick(T0Mode.NOW, T_1004_00_800) == 1_793_873_041_300_000  # 10:04:01.300


def test_b_next_minute_from_10_04_00_800() -> None:
    assert pick(T0Mode.NEXT_MINUTE, T_1004_00_800) == T0_US  # 10:05:00.000


def test_c_next_minute_skips_a_minute_that_is_too_soon() -> None:
    # 10:05:00 < now + arm_lead = 10:05:00.200
    assert pick(T0Mode.NEXT_MINUTE, T_1004_59_700) == 1_793_873_160_000_000  # 10:06:00.000


def test_d_now_rounds_a_fraction_of_a_frame_up() -> None:
    assert pick(T0Mode.NOW, NOW_1004_00_833) == 1_793_873_041_400_000  # 10:04:01.400


def test_e_utc_off_the_grid_is_refused() -> None:
    with pytest.raises(T0Invalid) as refused:
        pick(T0Mode.UTC, T_1004_00_800, UTC_1005_00_050)
    assert refused.value.reason is T0Reason.NOT_ON_GRID
    assert refused.value.reason.value == "T0_NOT_ON_GRID"


def test_f_utc_before_now_plus_arm_lead_is_refused() -> None:
    with pytest.raises(T0Invalid) as refused:
        pick(T0Mode.UTC, T_1004_00_800, UTC_1004_01_000)
    assert refused.value.reason is T0Reason.TOO_SOON
    assert refused.value.reason.value == "T0_TOO_SOON"
