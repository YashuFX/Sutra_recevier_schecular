"""choose_t0 beyond the goldens: bounds, reasons, validation and the grid invariant (P01 T2)."""

from __future__ import annotations

import pytest
from hypothesis import given
from hypothesis import strategies as st

from srs.domain.time.errors import T0Invalid, T0Reason, TimeConfigError
from srs.domain.time.t0 import T0Mode, choose_t0

FRAME_US = 100_000
ARM_LEAD_US = 500_000
US_PER_MINUTE = 60_000_000
MINUTE_START_US = 1_793_873_040_000_000  # 10:04:00Z, a whole minute
NOW_STRATEGY = st.integers(min_value=0, max_value=4 * 10**15)
FRAMES = st.sampled_from([1_000, 10_000, 50_000, 100_000, 1_000_000, 20_000_000])


def test_the_earliest_bound_is_inclusive() -> None:
    now_us = MINUTE_START_US
    exact = now_us + ARM_LEAD_US
    assert choose_t0(T0Mode.NOW, now_us, ARM_LEAD_US, FRAME_US) == exact
    assert choose_t0(T0Mode.UTC, now_us, ARM_LEAD_US, FRAME_US, exact) == exact
    with pytest.raises(T0Invalid) as refused:
        choose_t0(T0Mode.UTC, now_us, ARM_LEAD_US, FRAME_US, exact - FRAME_US)
    assert refused.value.reason is T0Reason.TOO_SOON


def test_next_minute_exactly_at_the_bound_is_kept() -> None:
    now_us = MINUTE_START_US + US_PER_MINUTE - ARM_LEAD_US
    assert choose_t0(T0Mode.NEXT_MINUTE, now_us, ARM_LEAD_US, FRAME_US) == (
        MINUTE_START_US + US_PER_MINUTE
    )


def test_a_valid_utc_request_is_returned_unchanged() -> None:
    requested = MINUTE_START_US + 5_000_000
    assert choose_t0(T0Mode.UTC, MINUTE_START_US, ARM_LEAD_US, FRAME_US, requested) == requested


def test_utc_mode_needs_a_requested_time() -> None:
    with pytest.raises(T0Invalid) as refused:
        choose_t0(T0Mode.UTC, MINUTE_START_US, ARM_LEAD_US, FRAME_US)
    assert refused.value.reason is T0Reason.UTC_MISSING


def test_off_grid_wins_over_too_soon() -> None:
    with pytest.raises(T0Invalid) as refused:
        choose_t0(T0Mode.UTC, MINUTE_START_US, ARM_LEAD_US, FRAME_US, MINUTE_START_US + 1)
    assert refused.value.reason is T0Reason.NOT_ON_GRID


@pytest.mark.parametrize("mode", list(T0Mode))
@pytest.mark.parametrize("frame_us", [0, -1, 70_000, 120_000_000])
def test_a_frame_that_does_not_divide_the_minute_is_refused(mode: T0Mode, frame_us: int) -> None:
    with pytest.raises(T0Invalid) as refused:
        choose_t0(mode, MINUTE_START_US, ARM_LEAD_US, frame_us, MINUTE_START_US)
    assert refused.value.reason is T0Reason.FRAME_US_INVALID


def test_a_negative_arm_lead_is_refused() -> None:
    with pytest.raises(TimeConfigError) as refused:
        choose_t0(T0Mode.NOW, MINUTE_START_US, -1, FRAME_US)
    assert refused.value.field == "arm_lead_us"


def test_a_zero_arm_lead_is_allowed() -> None:
    assert choose_t0(T0Mode.NOW, MINUTE_START_US, 0, FRAME_US) == MINUTE_START_US


def test_the_reason_values_are_the_api_codes() -> None:
    assert {reason.value for reason in T0Reason} == {
        "T0_NOT_ON_GRID",
        "T0_TOO_SOON",
        "T0_FRAME_US_INVALID",
        "T0_UTC_MISSING",
    }


@given(now_us=NOW_STRATEGY, frame_us=FRAMES, arm_lead_us=st.integers(0, 5_000_000))
def test_now_is_the_smallest_grid_point_at_or_after_the_bound(
    now_us: int, frame_us: int, arm_lead_us: int
) -> None:
    t0_us = choose_t0(T0Mode.NOW, now_us, arm_lead_us, frame_us)
    assert t0_us % frame_us == 0
    assert now_us + arm_lead_us <= t0_us < now_us + arm_lead_us + frame_us


@given(now_us=NOW_STRATEGY, frame_us=FRAMES, arm_lead_us=st.integers(0, 5_000_000))
def test_next_minute_is_a_whole_minute_on_the_grid_at_or_after_the_bound(
    now_us: int, frame_us: int, arm_lead_us: int
) -> None:
    t0_us = choose_t0(T0Mode.NEXT_MINUTE, now_us, arm_lead_us, frame_us)
    assert t0_us % US_PER_MINUTE == 0
    assert t0_us % frame_us == 0
    assert now_us + arm_lead_us <= t0_us < now_us + arm_lead_us + US_PER_MINUTE


@given(now_us=NOW_STRATEGY, frame_us=FRAMES)
def test_every_accepted_utc_request_is_on_the_grid_and_late_enough(
    now_us: int, frame_us: int
) -> None:
    requested = (now_us + ARM_LEAD_US) // frame_us * frame_us + frame_us  # on the grid, late enough
    t0_us = choose_t0(T0Mode.UTC, now_us, ARM_LEAD_US, frame_us, requested)
    assert t0_us == requested
    assert t0_us >= now_us + ARM_LEAD_US
