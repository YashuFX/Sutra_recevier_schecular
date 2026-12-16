"""ICD-03: fragmentation. Golden source: GT_ICD.md (ICD-03).

50 looks, n_rx 7, MTU 1472: at most 21 looks per datagram ((1472 - 22 - 20) / 68), frag_cnt 3 with
21 / 21 / 8 looks, every datagram <= 1472 B, reassembly gives the original plan, a missing or
duplicate fragment is a `FragmentError`. A codec vector, not a P04-legal frame (350 rx entries
against `max_rx_per_frame` 140): the codec does not enforce that limit, the compiler does.
"""

from __future__ import annotations

import itertools

import pytest
from tests.fixtures.icd import plan_of

from srs.domain.icd.codec import decode_datagram, encode_datagram
from srs.domain.icd.errors import FragmentError
from srs.domain.icd.fragment import fragment_plan, looks_per_datagram, reassemble_plan
from srs.domain.icd.messages import Datagram, FramePlanFragment

pytestmark = pytest.mark.gate("ICD-03")

MTU = 1472
N_LOOKS, N_RX = 50, 7
EXPECTED_SPLIT = (21, 21, 8)


def _datagrams() -> list[bytes]:
    fragments = fragment_plan(plan_of(N_LOOKS, N_RX), MTU)
    return [encode_datagram(Datagram(100 + i, 5_000 + i, f)) for i, f in enumerate(fragments)]


def _decoded(raw: list[bytes]) -> list[FramePlanFragment]:
    out = [decode_datagram(r).message for r in raw]
    assert all(isinstance(m, FramePlanFragment) for m in out)
    return [m for m in out if isinstance(m, FramePlanFragment)]


def test_icd_03_at_most_21_looks_per_datagram() -> None:
    assert looks_per_datagram(MTU, N_RX) == 21 == (1472 - 22 - 20) // 68


def test_icd_03_three_fragments_of_21_21_8_looks() -> None:
    fragments = fragment_plan(plan_of(N_LOOKS, N_RX), MTU)
    assert tuple(len(f.body.looks) for f in fragments) == EXPECTED_SPLIT
    assert [(f.frag_idx, f.frag_cnt) for f in fragments] == [(0, 3), (1, 3), (2, 3)]


def test_icd_03_every_datagram_fits_the_mtu() -> None:
    sizes = [len(raw) for raw in _datagrams()]
    assert sizes == [22 + 20 + 21 * 68, 22 + 20 + 21 * 68, 22 + 20 + 8 * 68]
    assert max(sizes) <= MTU


def test_icd_03_reassembly_gives_the_original_plan() -> None:
    plan = plan_of(N_LOOKS, N_RX)
    assert reassemble_plan(_decoded(_datagrams())) == plan


def test_icd_03_reassembly_does_not_depend_on_the_arrival_order() -> None:
    plan = plan_of(N_LOOKS, N_RX)
    fragments = _decoded(_datagrams())
    for order in itertools.permutations(fragments):
        assert reassemble_plan(list(order)) == plan


@pytest.mark.parametrize("missing", [0, 1, 2])
def test_icd_03_a_missing_fragment_is_a_fragment_error(missing: int) -> None:
    fragments = _decoded(_datagrams())
    del fragments[missing]
    with pytest.raises(FragmentError):
        reassemble_plan(fragments)


@pytest.mark.parametrize("repeated", [0, 1, 2])
def test_icd_03_a_duplicate_fragment_is_a_fragment_error(repeated: int) -> None:
    fragments = _decoded(_datagrams())
    fragments.append(fragments[repeated])
    with pytest.raises(FragmentError):
        reassemble_plan(fragments)
