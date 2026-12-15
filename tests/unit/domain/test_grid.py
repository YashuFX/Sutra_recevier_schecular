"""FrameGrid: validation, plan_target and the integer-only properties (P01 T1)."""

from __future__ import annotations

import dataclasses

import pytest
from hypothesis import given
from hypothesis import strategies as st

from srs.core.clock import FakeClock, SystemClock
from srs.domain.errors import InvariantError
from srs.domain.time.clock import Clock
from srs.domain.time.errors import TimeConfigError
from srs.domain.time.grid import FrameGrid, frame_us_is_valid

T0_US = 1_793_873_100_000_000
FRAME_US = 100_000
SPAN_US = 10**12
LEADS = st.integers(min_value=1, max_value=4)


def test_plan_target_is_the_tick_plus_the_lead() -> None:
    grid = FrameGrid(T0_US, FRAME_US)
    assert grid.plan_target(901, 2) == 903
    assert grid.plan_target(-5, 3) == -2


@given(k=st.integers(-(10**6), 10**6), lead=LEADS)
def test_send_time_is_the_start_of_the_frame_lead_earlier(k: int, lead: int) -> None:
    grid = FrameGrid(T0_US, FRAME_US)
    assert grid.send_time_us(k, lead) == grid.start_of(k) - lead * FRAME_US


@given(tick=st.integers(-(10**6), 10**6), lead=LEADS)
def test_the_frame_planned_at_a_tick_is_sent_exactly_at_that_tick(tick: int, lead: int) -> None:
    grid = FrameGrid(T0_US, FRAME_US)
    assert grid.send_time_us(grid.plan_target(tick, lead), lead) == grid.start_of(tick)


@given(
    t_us=st.integers(-SPAN_US, SPAN_US),
    frame_us=st.sampled_from([1, 1_000, 10_000, 50_000, 100_000, 1_000_000, 60_000_000]),
)
def test_frame_of_floors_and_stays_an_int(t_us: int, frame_us: int) -> None:
    grid = FrameGrid(T0_US, frame_us)
    k = grid.frame_of(t_us)
    assert isinstance(k, int)
    assert grid.start_of(k) <= t_us < grid.start_of(k + 1)
    assert grid.met_us(grid.start_of(k)) == k * frame_us


def test_one_microsecond_before_a_boundary_is_the_previous_frame() -> None:
    grid = FrameGrid(T0_US, FRAME_US)
    assert grid.frame_of(T0_US - 1) == -1
    assert grid.frame_of(T0_US) == 0
    assert grid.frame_of(T0_US + FRAME_US - 1) == 0


@pytest.mark.parametrize("frame_us", [0, -100_000, 70_000, 100_001, 120_000_000])
def test_a_frame_that_does_not_divide_the_minute_is_refused(frame_us: int) -> None:
    assert not frame_us_is_valid(frame_us)
    with pytest.raises(TimeConfigError) as refused:
        FrameGrid(T0_US, frame_us)
    assert refused.value.field == "frame_us"
    assert isinstance(refused.value, InvariantError)


@pytest.mark.parametrize("lead", [0, -1])
def test_a_lead_below_one_frame_is_refused(lead: int) -> None:
    grid = FrameGrid(T0_US, FRAME_US)
    with pytest.raises(TimeConfigError, match="lead_frames"):
        grid.send_time_us(5, lead)
    with pytest.raises(TimeConfigError, match="lead_frames"):
        grid.plan_target(5, lead)


def test_the_grid_is_frozen() -> None:
    grid = FrameGrid(T0_US, FRAME_US)
    with pytest.raises(dataclasses.FrozenInstanceError):
        grid.t0_us = 0  # type: ignore[misc] # frozen on purpose: T0 never moves (RULES A9)


def test_the_core_clocks_satisfy_the_domain_clock_port() -> None:
    clocks: list[Clock] = [SystemClock(), FakeClock(T0_US)]
    assert all(isinstance(clock.now_us(), int) for clock in clocks)
