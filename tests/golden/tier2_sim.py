"""A frame-by-frame run of Tier 2 for the aging tests (T2-03 and the T4 sequence).

Test support only: the product has no loop yet (P07 / P09). It does what the caller of
`pack_frame` does each frame: offer the queue plus the new arrivals, hand `spill_out` on as the
next carry-in (`next_carry_in_us`) and age what was deferred (`next_ages`). Look ids must be
unique over the whole run.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field

from srs.domain.tier2.config import Tier2Config
from srs.domain.tier2.model import FramePack, LookDemand
from srs.domain.tier2.pack import pack_frame
from srs.domain.tier2.sequence import next_ages, next_carry_in_us


@dataclass(slots=True)
class RunResult:
    """What a run did: every frame's pack, the frame each look arrived in and was placed in."""

    packs: list[FramePack] = field(default_factory=list)
    arrived: dict[int, int] = field(default_factory=dict)
    placed: dict[int, int] = field(default_factory=dict)
    queue: tuple[LookDemand, ...] = ()

    def wait_frames(self, look_id: int, last_frame: int) -> int:
        """Frames between arrival and placement (still waiting: until `last_frame`)."""
        return self.placed.get(look_id, last_frame) - self.arrived[look_id]


def run_frames(
    arrivals: Sequence[Sequence[LookDemand]], frames: int, config: Tier2Config, first_k: int = 0
) -> RunResult:
    """Frames `first_k` .. `first_k + frames - 1`; `arrivals[i]` arrives in frame `first_k + i`."""
    result = RunResult()
    carry_in_us = 0
    queue: tuple[LookDemand, ...] = ()
    for index in range(frames):
        frame_k = first_k + index
        new = tuple(arrivals[index]) if index < len(arrivals) else ()
        result.arrived.update({demand.look_id: frame_k for demand in new})
        offered = (*queue, *new)
        pack = pack_frame(frame_k, offered, carry_in_us, config)
        result.packs.append(pack)
        result.placed.update({look.look_id: frame_k for look in pack.placed})
        queue, carry_in_us = next_ages(pack, offered), next_carry_in_us(pack)
    result.queue = queue
    return result
