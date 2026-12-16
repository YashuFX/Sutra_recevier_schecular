"""The canonical bytes of a `FramePack` and their sha256 (P04 T2-07, RULES R3.9).

Same form as `tier1/result.py` (P03 T1-06): JSON with sorted keys and no spaces, ASCII, every
value an integer or a fixed text, so the same inputs give the same bytes in every process and
whatever the order the demands arrived in. The class is written as its name, the deferral reason
as its code. Changing this format changes the recorded T2-07 hash and needs an ADR.
"""

from __future__ import annotations

import hashlib
import json
from typing import Any

from srs.domain.tier2.model import Deferral, FramePack, PlacedLook


def _placed_json(look: PlacedLook) -> dict[str, Any]:
    return {
        "look_id": look.look_id,
        "task_id": look.task_id,
        "cls": look.cls.name,
        "offset_us": look.offset_us,
        "dwell_us": look.dwell_us,
        "n_rx": look.n_rx,
    }


def _deferral_json(deferral: Deferral) -> dict[str, Any]:
    return {"look_id": deferral.look_id, "reason": deferral.reason.value}


def canonical_form(pack: FramePack) -> dict[str, Any]:
    """The pack as plain JSON values: placed in time order, deferred in walk order."""
    return {
        "frame_k": pack.frame_k,
        "carry_in_us": pack.carry_in_us,
        "placed": [_placed_json(look) for look in pack.placed],
        "deferred": [_deferral_json(deferral) for deferral in pack.deferred],
        "spill_out_us": pack.spill_out_us,
    }


def canonical_json(pack: FramePack) -> str:
    """Sorted keys, no spaces, ASCII: the same inputs give the same bytes (R3.9)."""
    return json.dumps(
        canonical_form(pack), sort_keys=True, separators=(",", ":"), ensure_ascii=True
    )


def pack_sha256(pack: FramePack) -> str:
    return hashlib.sha256(canonical_json(pack).encode("ascii")).hexdigest()
