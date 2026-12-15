"""Pause, resume and stop as frame arithmetic on a fixed T0 (ARCHITECTURE section 3, GT C-06/C-07).

None of these functions can move T0: they only read the `FrameGrid`, and every result carries
`t0_us` so the caller can see it (RULES A9). The state check belongs to `state.transition`.

"Already sent" (P00 PHASE-CHECK N3): at `now`, every frame <= frame_of(now) + lead_frames has been
sent, because tick k sends frame k + lead_frames at start_of(k).
"""

from __future__ import annotations

from dataclasses import dataclass

from srs.domain.errors import DomainError
from srs.domain.time.grid import FrameGrid, require_lead_frames


class StopInPast(DomainError):  # noqa: N818 -- a request refusal like T0Invalid, not a fault
    """`at_us` is before `now_us`: the frames before now cannot be cancelled."""

    code = "STOP_IN_PAST"


@dataclass(frozen=True, slots=True)
class PausePlan:
    """What a pause at `now` leaves behind."""

    t0_us: int
    last_sent_frame: int  # frames up to here stay committed (A8: only LOOK_CANCEL changes them)
    first_empty_frame: int  # the first frame no plan is sent for


@dataclass(frozen=True, slots=True)
class ResumePlan:
    """What a resume at `now` schedules on the same T0."""

    t0_us: int
    next_tick_frame: int  # the first tick that plans again
    planned_frame: int  # the frame that tick plans: next_tick_frame + lead_frames
    planned_start_us: int  # when that frame executes


@dataclass(frozen=True, slots=True)
class StopPlan:
    """What a stop at `at_us`, requested at `now`, cancels and freezes."""

    t0_us: int
    first_stopped_frame: int  # no frame from here on is planned or executed
    cancel_frames: tuple[int, ...]  # already sent and not to run: LOOK_CANCEL for each
    met_frozen_us: int  # MET at the stop: at_us - T0


def last_sent_frame(grid: FrameGrid, lead_frames: int, now_us: int) -> int:
    """The newest frame whose plan has been sent at `now_us`: frame_of(now) + lead_frames."""
    require_lead_frames(lead_frames)
    return grid.frame_of(now_us) + lead_frames


def pause(grid: FrameGrid, lead_frames: int, now_us: int) -> PausePlan:
    """Pause at `now_us`: sent frames are kept, the next one is the first left empty."""
    sent = last_sent_frame(grid, lead_frames, now_us)
    return PausePlan(t0_us=grid.t0_us, last_sent_frame=sent, first_empty_frame=sent + 1)


def resume(grid: FrameGrid, lead_frames: int, now_us: int) -> ResumePlan:
    """Resume at `now_us`: the next tick plans as normal, on the unchanged T0."""
    require_lead_frames(lead_frames)
    tick = grid.frame_of(now_us) + 1
    planned = grid.plan_target(tick, lead_frames)
    return ResumePlan(
        t0_us=grid.t0_us,
        next_tick_frame=tick,
        planned_frame=planned,
        planned_start_us=grid.start_of(planned),
    )


def _first_frame_starting_at_or_after(grid: FrameGrid, t_us: int) -> int:
    """frame_of(t) when t is a frame start, else the next frame (ARCHITECTURE section 3)."""
    k = grid.frame_of(t_us)
    return k if grid.start_of(k) >= t_us else k + 1


def stop(grid: FrameGrid, lead_frames: int, at_us: int, now_us: int) -> StopPlan:
    """Stop at `at_us`, asked for at `now_us`.

    ASSUMPTION (P01 S2): a frame that starts at or after `at_us` must not run, so the first
    stopped frame is the first frame *starting* at or after `at_us`. For an `at_us` on the grid
    (every golden) that is frame_of(at_us), as in N3; an off-grid `at_us` rounds up. A stop in
    the past raises `StopInPast`.
    """
    if at_us < now_us:
        raise StopInPast(f"at_us {at_us} is before now {now_us}")
    first_stopped = _first_frame_starting_at_or_after(grid, at_us)
    sent = last_sent_frame(grid, lead_frames, now_us)
    return StopPlan(
        t0_us=grid.t0_us,
        first_stopped_frame=first_stopped,
        cancel_frames=tuple(range(first_stopped, sent + 1)),
        met_frozen_us=grid.met_us(at_us),
    )
