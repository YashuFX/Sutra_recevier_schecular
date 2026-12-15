"""pause / resume / stop beyond the goldens: edges, errors and the T0 property (P01 T4)."""

from __future__ import annotations

from dataclasses import FrozenInstanceError

import pytest
from hypothesis import given
from hypothesis import strategies as st
from tests.golden.core_fixture import FRAME_US, LEAD_FRAMES, T0_US

from srs.domain.errors import InvariantError
from srs.domain.experiment.control import StopInPast, last_sent_frame, pause, resume, stop
from srs.domain.experiment.state import Command, ExperimentState, IllegalTransition, transition
from srs.domain.time.grid import FrameGrid

GRID = FrameGrid(t0_us=T0_US, frame_us=FRAME_US)
SPAN_US = 10**9
NOW_STRATEGY = st.integers(min_value=T0_US - SPAN_US, max_value=T0_US + SPAN_US)
SAMPLE_FRAMES = (-10, -1, 0, 1, 2, 599, 10_000)  # before T0, at T0 and far after it


def test_a_stop_far_ahead_cancels_nothing() -> None:
    now_us = T0_US + 600_000_000
    plan = stop(GRID, LEAD_FRAMES, now_us + 5_000_000, now_us)
    assert plan.cancel_frames == ()
    assert plan.first_stopped_frame == GRID.frame_of(now_us) + 50


def test_a_stop_now_cancels_every_sent_frame_after_the_running_one() -> None:
    now_us = T0_US + 600_000_000  # frame 6000 starts exactly now
    plan = stop(GRID, LEAD_FRAMES, now_us, now_us)
    assert plan.cancel_frames == (6000, 6001, 6002)


def test_an_off_grid_stop_rounds_up_to_the_next_frame_start() -> None:
    now_us = T0_US + 120_000_000
    plan = stop(GRID, LEAD_FRAMES, now_us + 50_000, now_us)
    assert plan.first_stopped_frame == 1201
    assert plan.cancel_frames == (1201, 1202)
    assert plan.met_frozen_us == 120_050_000


def test_a_stop_in_the_past_is_refused() -> None:
    with pytest.raises(StopInPast):
        stop(GRID, LEAD_FRAMES, T0_US, T0_US + 1)


@pytest.mark.parametrize("lead_frames", [0, -1])
def test_a_lead_below_one_frame_is_refused(lead_frames: int) -> None:
    with pytest.raises(InvariantError):
        pause(GRID, lead_frames, T0_US)
    with pytest.raises(InvariantError):
        resume(GRID, lead_frames, T0_US)
    with pytest.raises(InvariantError):
        stop(GRID, lead_frames, T0_US, T0_US)


def test_pause_before_t0_uses_negative_frames() -> None:
    plan = pause(GRID, LEAD_FRAMES, T0_US - 250_000)
    assert (plan.last_sent_frame, plan.first_empty_frame) == (-1, 0)


@given(now_us=NOW_STRATEGY, lead_frames=st.integers(min_value=1, max_value=4))
def test_a_resume_right_after_a_pause_plans_the_first_empty_frame(
    now_us: int, lead_frames: int
) -> None:
    paused = pause(GRID, lead_frames, now_us)
    resumed = resume(GRID, lead_frames, now_us)
    assert resumed.next_tick_frame == GRID.frame_of(now_us) + 1
    assert resumed.planned_frame == resumed.next_tick_frame + lead_frames
    assert resumed.planned_frame == paused.first_empty_frame
    assert resumed.planned_start_us == GRID.start_of(resumed.planned_frame)


@given(now_us=NOW_STRATEGY, ahead_us=st.integers(min_value=0, max_value=SPAN_US))
def test_stop_cancels_only_sent_frames_that_would_run(now_us: int, ahead_us: int) -> None:
    plan = stop(GRID, LEAD_FRAMES, now_us + ahead_us, now_us)
    sent = last_sent_frame(GRID, LEAD_FRAMES, now_us)
    assert all(plan.first_stopped_frame <= k <= sent for k in plan.cancel_frames)
    assert GRID.start_of(plan.first_stopped_frame) >= now_us + ahead_us
    assert GRID.start_of(plan.first_stopped_frame - 1) < now_us + ahead_us
    assert plan.met_frozen_us == now_us + ahead_us - T0_US


COMMANDS = st.sampled_from(list(Command))
STEPS = st.lists(st.tuples(COMMANDS, st.integers(min_value=0, max_value=5_000_000)), max_size=60)


@given(steps=STEPS)
def test_t0_never_changes_across_any_command_sequence(steps: list[tuple[Command, int]]) -> None:
    state = ExperimentState.ARMED
    now_us = T0_US
    for command, advance_us in steps:
        now_us += advance_us
        try:
            event = transition(state, command, now_us)
        except IllegalTransition:
            continue
        state = event.to_state
        results = _run_control(command, now_us)
        assert all(result == T0_US for result in results)
        assert GRID.t0_us == T0_US
        assert GRID.start_of(0) == T0_US
        assert all(GRID.start_of(k) == T0_US + k * FRAME_US for k in SAMPLE_FRAMES)


def test_the_grid_cannot_be_reassigned() -> None:
    """T0 is fixed at Start (RULES A9): the frozen grid refuses both of its fields."""
    with pytest.raises(FrozenInstanceError):
        GRID.t0_us = T0_US + FRAME_US  # type: ignore[misc]  # the assignment is the thing tested
    with pytest.raises(FrozenInstanceError):
        GRID.frame_us = FRAME_US * 2  # type: ignore[misc]  # same
    assert GRID.t0_us == T0_US


def _run_control(command: Command, now_us: int) -> list[int]:
    """The `t0_us` carried by whatever control result `command` produces (none for others)."""
    if command is Command.PAUSE:
        return [pause(GRID, LEAD_FRAMES, now_us).t0_us]
    if command is Command.RESUME:
        return [resume(GRID, LEAD_FRAMES, now_us).t0_us]
    if command is Command.STOP:
        return [stop(GRID, LEAD_FRAMES, now_us + FRAME_US, now_us).t0_us]
    return []
