"""The compiled plan of one frame: wire bytes' source, plus what stays off the wire (P05 D5, D8).

`FramePlan.body` is exactly what goes on the wire and what `sha256` covers (`frame_plan_digest`:
the encoded unfragmented body, so the digest cannot depend on anything else). The per-look
`CueEvaluation` (DEGRADED reasons) is **plan metadata outside the digest** (DEC-029 rule 5): the
board never sees DEGRADED, FRAME_PLAN `flags` is 0, and P10 reads the reasons from the persisted
plan. The demand-id to wire-look-id map is carried for rtcore (P08), which stores both.
"""

from __future__ import annotations

from dataclasses import dataclass

from srs.domain.icd.messages import FramePlanBody, PlanLook
from srs.domain.orbit.cue import CueEvaluation


@dataclass(frozen=True, slots=True)
class CompiledLook:
    """A wire look with the demand id it came from and its (non-wire) cue evaluation."""

    demand_id: int
    wire: PlanLook
    cue: CueEvaluation


@dataclass(frozen=True, slots=True)
class FramePlan:
    """The plan of frame `frame_id`: the wire body, its sha256 and the non-wire metadata."""

    body: FramePlanBody
    sha256: str
    looks: tuple[CompiledLook, ...]

    @property
    def id_map(self) -> tuple[tuple[int, int], ...]:
        """(demand id, wire look_id) per look, in time order."""
        return tuple((look.demand_id, look.wire.look_id) for look in self.looks)

    def look_id_of(self, demand_id: int) -> int | None:
        """The wire look_id of a demand placed in this frame, or None."""
        return dict(self.id_map).get(demand_id)
