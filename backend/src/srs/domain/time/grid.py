"""The frame grid of one experiment: frame k starts at T0 + k * frame_us (DEC-003, RULES A9).

All values are int64 microseconds UTC and all arithmetic is integer (RULES R4.4). `//` floors,
so a time before T0 lands in a negative frame and `frame_of` stays correct there (GT C-01).
"""

from __future__ import annotations

from dataclasses import dataclass

from srs.domain.time.errors import TimeConfigError
from srs.domain.time.units import FRAME_GRID_PERIOD_US, MIN_LEAD_FRAMES


def frame_us_is_valid(frame_us: int) -> bool:
    """True when `frame_us` is positive and divides the minute (P01 T2)."""
    return frame_us > 0 and FRAME_GRID_PERIOD_US % frame_us == 0


def require_lead_frames(lead_frames: int) -> None:
    """Refuse a send lead below one frame."""
    if lead_frames < MIN_LEAD_FRAMES:
        raise TimeConfigError("lead_frames", f"must be >= {MIN_LEAD_FRAMES}, got {lead_frames}")


@dataclass(frozen=True, slots=True)
class FrameGrid:
    """T0 and the frame length. T0 never changes once the experiment started (RULES A9)."""

    t0_us: int
    frame_us: int

    def __post_init__(self) -> None:
        if not frame_us_is_valid(self.frame_us):
            raise TimeConfigError(
                "frame_us", f"must be positive and divide {FRAME_GRID_PERIOD_US} us"
            )

    def frame_of(self, t_us: int) -> int:
        """The frame containing `t_us`: floor((t - T0) / frame_us), negative before T0."""
        return (t_us - self.t0_us) // self.frame_us

    def start_of(self, k: int) -> int:
        """Start of frame `k`: T0 + k * frame_us."""
        return self.t0_us + k * self.frame_us

    def met_us(self, t_us: int) -> int:
        """Mission elapsed time: negative before T0."""
        return t_us - self.t0_us

    def send_time_us(self, k: int, lead_frames: int) -> int:
        """When the plan of frame `k` must go out: the start of frame k - lead_frames."""
        require_lead_frames(lead_frames)
        return self.start_of(k - lead_frames)

    def plan_target(self, tick_k: int, lead_frames: int) -> int:
        """The frame that tick `tick_k` plans: k + lead_frames."""
        require_lead_frames(lead_frames)
        return tick_k + lead_frames
