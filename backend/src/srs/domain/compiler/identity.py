"""Wire identities of a compiled look: `look_id`, `task_id` (P05 D5, DEC-028, DEC-029 rule 4).

New code. The wire `look_id` is assigned after packing, structurally from (frame, order):

    look_id = (frame_id mod 2^24) * 2^8 + order        order = index in `FramePack.placed`

so it is unique within an experiment for 2^24 frames (19.4 days at 100 ms) and needs no state.
It is a bijection on (frame mod 2^24, order), never a hash (CMP-01: 10^6 hashed ids in 2^32 would
collide about 116 times). Past 2^24 frames the id wraps; the P06 look row is keyed by
(experiment_id, frame_id, look_id), so the wrap costs nothing (DEC-030). Look id 0 (frame 0,
order 0) is valid. An order of 256 or more would collide with the next frame: a typed error.

The wire `task_id` is a tag, not a key: the low 32 bits of the task id, forced to 0xFFFF_FFFF when
the id is non-zero but its low 32 bits are 0; 0 means no task (a search look). Reports are
correlated by `look_id` only.
"""

from __future__ import annotations

from srs.domain.compiler.config import LOOK_ORDER_LIMIT, ORDER_BITS
from srs.domain.compiler.errors import CompileInputInvalid, LookOrderOverflow
from srs.domain.tier2.model import LookClass

FRAME_ID_BITS = 24  # DEC-028 rule 1: the frame part of the look_id (U32 = 24 + ORDER_BITS)
FRAME_ID_MASK = (1 << FRAME_ID_BITS) - 1
TASK_ID_MASK = 0xFFFF_FFFF
TASK_ID_TAG_FOR_ZERO_LOW_BITS = 0xFFFF_FFFF  # a non-zero id must never read as "no task"


def wire_look_id(frame_id: int, order: int) -> int:
    """The u32 look_id of the look at index `order` of frame `frame_id` (DEC-028 rule 1)."""
    if frame_id < 0:
        raise CompileInputInvalid(None, "frame_id", f"must be >= 0, got {frame_id}")
    if not 0 <= order < LOOK_ORDER_LIMIT:
        raise LookOrderOverflow(order, LOOK_ORDER_LIMIT)
    return ((frame_id & FRAME_ID_MASK) << ORDER_BITS) | order


def wire_task_id(task_id: int, cls: LookClass, demand_id: int | None = None) -> int:
    """The u32 task tag of a look (DEC-028 rule 2); a search look has no task: 0."""
    if task_id < 0:
        raise CompileInputInvalid(demand_id, "task_id", f"must be >= 0, got {task_id}")
    if cls is LookClass.SEARCH:
        return 0
    tag = task_id & TASK_ID_MASK
    return TASK_ID_TAG_FOR_ZERO_LOW_BITS if task_id != 0 and tag == 0 else tag
