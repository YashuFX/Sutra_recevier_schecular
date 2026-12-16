"""Tier 2 values: a look demand, a placed look and the frame pack (P04 T1).

`LookDemand` is what Tier 1 / the tracker ask of the frame: one look of `dwell_us` for task
`task_id`, due by frame `deadline_frame` (None: no deadline, as a search look). `FramePack` is
what `pack_frame` answers: the looks in time order with their offsets, every deferral with its
reason (the explanation), the part of the last look that spills into the next frame, and the
carry-in it started from. All values are whole microseconds (RULES R4.4).

ASSUMPTION (P05 maps it): the numeric value of `LookClass` is the sort rank (confirm first); the
ICD `class` byte is defined by the compiler, not here.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum, IntEnum

from srs.domain.errors import InvariantError


class LookClass(IntEnum):
    """Class of a look; a lower value is served first (confirm > track > cued > search)."""

    CONFIRM = 0
    TRACK = 1
    CUED = 2
    SEARCH = 3


class DeferReason(Enum):
    """Why a demand was not placed in this frame; first failing test of the walk (DEC-026)."""

    NO_ROOM = "NO_ROOM"
    SEARCH_SHARE = "SEARCH_SHARE"
    RX_LIMIT = "RX_LIMIT"


# DEC-027: aging promotes along search -> cued -> track, never to confirm.
PROMOTION_LADDER = (LookClass.SEARCH, LookClass.CUED, LookClass.TRACK)


def promoted_class(cls: LookClass, age: int, age_promote: int) -> LookClass:
    """The class used for **sorting** only: `age // age_promote` steps up the ladder (DEC-027).

    The share, the spill rule and the ICD class always use the original class.
    """
    if cls not in PROMOTION_LADDER:
        return cls
    steps = age // age_promote
    return PROMOTION_LADDER[min(len(PROMOTION_LADDER) - 1, PROMOTION_LADDER.index(cls) + steps)]


@dataclass(frozen=True, slots=True)
class LookDemand:
    """One look asked of a frame. `look_id` breaks every tie, so it must be unique per frame."""

    look_id: int
    task_id: int
    cls: LookClass
    dwell_us: int
    deadline_frame: int | None
    n_rx: int
    age: int = 0

    def __post_init__(self) -> None:
        if self.dwell_us <= 0:
            raise InvariantError("dwell_us", "must be > 0")
        if self.n_rx < 0 or self.age < 0:
            raise InvariantError("n_rx", "n_rx and age must be >= 0")


@dataclass(frozen=True, slots=True)
class PlacedLook:
    """A look with its start offset inside the frame (the spill look may end after the frame)."""

    look_id: int
    task_id: int
    cls: LookClass
    offset_us: int
    dwell_us: int
    n_rx: int

    @property
    def end_us(self) -> int:
        return self.offset_us + self.dwell_us


@dataclass(frozen=True, slots=True)
class Deferral:
    """One deferred demand and the reason, in walk order."""

    look_id: int
    reason: DeferReason


@dataclass(frozen=True, slots=True)
class FramePack:
    """The answer for frame `frame_k`: `placed` in time order (the spill look, if any, last)."""

    frame_k: int
    carry_in_us: int
    placed: tuple[PlacedLook, ...]
    deferred: tuple[Deferral, ...]
    spill_out_us: int
