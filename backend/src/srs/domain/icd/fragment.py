"""FRAME_PLAN fragmentation to the MTU and strict reassembly (P05 S2; GT_ICD ICD-03).

New code. A datagram is `OVERHEAD` 22 B (header and CRC) + the 20 B body header + whole looks of
`40 + 4 * n_rx` B each, and may not exceed the MTU (default 1472, GT_ICD; UDP over Ethernet 1500).
With every look at `n_rx` entries that is `floor((mtu - 22 - 20) / (40 + 4 * n_rx))` looks per
datagram (21 for n_rx 7, so 50 looks go out as 21 / 21 / 8). Looks are never split and keep their
time order; each fragment carries the plan's `experiment_id`, `frame_id`, `t_frame_us` and `flags`
and its own `frag_idx` of `frag_cnt`. Looks of different `n_rx` are packed greedily by size.

`reassemble_plan` accepts the fragments in any arrival order and refuses a gap, a duplicate, an
index outside the count, fragments that disagree on the plan header, or an empty set
(`FragmentError`): the plan is whole or there is none. The digest (`frame_plan_digest`) is over the
unfragmented body, so fragmenting, resending or re-fragmenting at another MTU never changes it.

The codec does not enforce `max_rx_per_frame` (the compiler does), and the whole plan still has to
fit the u8 `n_looks` of the digest body (at most 255 looks, FND-021).
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import replace

from srs.domain.icd.codec import OVERHEAD
from srs.domain.icd.errors import FragmentError
from srs.domain.icd.frame_plan import BODY_HEADER_SIZE, LOOK_FIXED_SIZE, RX_ENTRY_SIZE
from srs.domain.icd.messages import FramePlanBody, FramePlanFragment, PlanLook
from srs.domain.icd.wire import U8_MAX, U16_MAX

MTU_BYTES = 1472  # GT_ICD: UDP over Ethernet 1500 (ASSUMPTION, P05 phase file)


def look_size(n_rx: int) -> int:
    """Bytes of one look with `n_rx` receive entries."""
    return LOOK_FIXED_SIZE + RX_ENTRY_SIZE * n_rx


def looks_per_datagram(mtu: int, n_rx: int) -> int:
    """`floor((mtu - 22 - 20) / (40 + 4 * n_rx))`: whole looks that fit one datagram."""
    return (mtu - OVERHEAD - BODY_HEADER_SIZE) // look_size(n_rx)


def _budget(mtu: int) -> int:
    """Bytes of looks one datagram can carry at `mtu`."""
    if not OVERHEAD + BODY_HEADER_SIZE <= mtu <= OVERHEAD + U16_MAX:
        raise FragmentError(
            f"mtu {mtu} is outside {OVERHEAD + BODY_HEADER_SIZE}..{OVERHEAD + U16_MAX}"
        )
    return mtu - OVERHEAD - BODY_HEADER_SIZE


def _groups(looks: Sequence[PlanLook], budget: int) -> list[tuple[PlanLook, ...]]:
    """Consecutive looks cut into groups of at most `budget` bytes (and 255 looks)."""
    groups: list[list[PlanLook]] = [[]]
    used = 0
    for look in looks:
        size = look_size(look.n_rx)
        if size > budget:
            raise FragmentError(f"look {look.look_id} is {size} B, a datagram holds {budget} B")
        if used + size > budget or len(groups[-1]) == U8_MAX:
            groups.append([])
            used = 0
        groups[-1].append(look)
        used += size
    return [tuple(group) for group in groups]


def fragment_plan(body: FramePlanBody, mtu: int = MTU_BYTES) -> tuple[FramePlanFragment, ...]:
    """`body` as the FRAME_PLAN fragments (an empty plan is one fragment with no looks)."""
    groups = _groups(body.looks, _budget(mtu))
    if len(groups) > U8_MAX:
        raise FragmentError(f"{len(groups)} fragments exceed the u8 frag_cnt")
    return tuple(
        FramePlanFragment(replace(body, looks=group), idx, len(groups))
        for idx, group in enumerate(groups)
    )


def _same_plan(first: FramePlanBody, other: FramePlanBody) -> bool:
    return (first.experiment_id, first.frame_id, first.t_frame_us, first.flags) == (
        other.experiment_id,
        other.frame_id,
        other.t_frame_us,
        other.flags,
    )


def reassemble_plan(fragments: Sequence[FramePlanFragment]) -> FramePlanBody:
    """The whole plan from its fragments, in any order; a gap or a duplicate is `FragmentError`."""
    if not fragments:
        raise FragmentError("no fragments")
    first = fragments[0]
    by_idx: dict[int, FramePlanFragment] = {}
    for fragment in fragments:
        if fragment.frag_cnt != first.frag_cnt or not _same_plan(first.body, fragment.body):
            raise FragmentError(f"fragment {fragment.frag_idx} belongs to another plan")
        if not 0 <= fragment.frag_idx < fragment.frag_cnt:
            raise FragmentError(
                f"frag_idx {fragment.frag_idx} is outside 0..{fragment.frag_cnt - 1}"
            )
        if fragment.frag_idx in by_idx:
            raise FragmentError(f"duplicate fragment {fragment.frag_idx}")
        by_idx[fragment.frag_idx] = fragment
    missing = [idx for idx in range(first.frag_cnt) if idx not in by_idx]
    if missing:
        raise FragmentError(f"missing fragments {missing} of {first.frag_cnt}")
    looks = tuple(look for idx in range(first.frag_cnt) for look in by_idx[idx].body.looks)
    return replace(first.body, looks=looks)
