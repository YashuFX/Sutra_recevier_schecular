"""Fragmentation and reassembly beyond ICD-03: MTU arithmetic, mixed `n_rx`, refusals (P05 T3)."""

from __future__ import annotations

from dataclasses import replace

import pytest
from tests.fixtures.icd import icd_02_body, plan_of

from srs.domain.icd.codec import OVERHEAD, encode_datagram
from srs.domain.icd.errors import FragmentError
from srs.domain.icd.fragment import (
    MTU_BYTES,
    fragment_plan,
    look_size,
    looks_per_datagram,
    reassemble_plan,
)
from srs.domain.icd.frame_plan import BODY_HEADER_SIZE, frame_plan_digest
from srs.domain.icd.messages import Datagram, FramePlanFragment


def _wire_size(fragment: FramePlanFragment) -> int:
    return len(encode_datagram(Datagram(0, 0, fragment)))


def test_the_default_mtu_is_1472() -> None:
    assert MTU_BYTES == 1472


@pytest.mark.parametrize(
    ("n_rx", "per_datagram"), [(1, 32), (2, 29), (3, 27), (7, 21), (20, 11), (255, 1)]
)
def test_looks_per_datagram_is_the_floor_of_the_budget_over_the_look_size(
    n_rx: int, per_datagram: int
) -> None:
    assert looks_per_datagram(1472, n_rx) == per_datagram
    assert per_datagram == (1472 - 22 - 20) // (40 + 4 * n_rx)
    assert look_size(n_rx) == 40 + 4 * n_rx


@pytest.mark.parametrize("n_rx", [1, 2, 3, 7, 20, 255])
def test_the_fragmenter_agrees_with_the_formula_and_fits_the_mtu(n_rx: int) -> None:
    per_datagram = looks_per_datagram(MTU_BYTES, n_rx)
    n_looks = min(2 * per_datagram + 1, 255)
    fragments = fragment_plan(plan_of(n_looks, n_rx))
    assert max(len(f.body.looks) for f in fragments) == per_datagram
    assert all(_wire_size(f) <= MTU_BYTES for f in fragments)
    assert reassemble_plan(fragments) == plan_of(n_looks, n_rx)


def test_one_look_more_than_fits_starts_a_new_datagram() -> None:
    assert len(fragment_plan(plan_of(21, 7))) == 1
    assert len(fragment_plan(plan_of(22, 7))) == 2
    assert [len(f.body.looks) for f in fragment_plan(plan_of(22, 7))] == [21, 1]


def test_a_plan_that_fits_is_one_fragment_of_index_0_of_1() -> None:
    (only,) = fragment_plan(icd_02_body())
    assert (only.frag_idx, only.frag_cnt, only.body) == (0, 1, icd_02_body())


def test_an_empty_plan_is_one_fragment_with_no_looks() -> None:
    body = replace(icd_02_body(), looks=())
    (only,) = fragment_plan(body)
    assert only == FramePlanFragment(body, 0, 1)
    assert reassemble_plan((only,)) == body


def test_looks_of_different_n_rx_are_packed_by_size_in_order() -> None:
    plan = plan_of(30, 1)
    looks = tuple(
        replace(look, rx=look.rx * (1 + (i * 3) % 7)) for i, look in enumerate(plan.looks)
    )
    mixed = replace(plan, looks=looks)
    fragments = fragment_plan(mixed)
    assert len(fragments) > 1
    assert all(_wire_size(f) <= MTU_BYTES for f in fragments)
    assert [look for f in fragments for look in f.body.looks] == list(looks)  # order kept
    assert reassemble_plan(fragments) == mixed


def test_a_smaller_mtu_makes_more_fragments_of_the_same_plan() -> None:
    plan = plan_of(50, 7)
    small = fragment_plan(plan, 600)
    assert len(small) > len(fragment_plan(plan, MTU_BYTES))
    assert all(_wire_size(f) <= 600 for f in small)
    assert reassemble_plan(small) == plan


def test_the_digest_survives_every_re_fragmentation() -> None:
    """D6: the digest is over the unfragmented body, so the MTU never moves it."""
    plan = plan_of(50, 7)
    digest = frame_plan_digest(plan)
    for mtu in (MTU_BYTES, 1200, 600, 200):
        assert frame_plan_digest(reassemble_plan(fragment_plan(plan, mtu))) == digest


def test_a_look_larger_than_a_datagram_is_a_fragment_error() -> None:
    plan = plan_of(1, 7)
    smallest_mtu = OVERHEAD + BODY_HEADER_SIZE + look_size(7) - 1
    with pytest.raises(FragmentError):
        fragment_plan(plan, smallest_mtu)
    assert len(fragment_plan(plan, smallest_mtu + 1)) == 1


@pytest.mark.parametrize("mtu", [0, OVERHEAD + BODY_HEADER_SIZE - 1, OVERHEAD + 65_536])
def test_an_mtu_outside_what_the_wire_can_carry_is_refused(mtu: int) -> None:
    with pytest.raises(FragmentError):
        fragment_plan(plan_of(1, 1), mtu)


def test_255_fragments_is_the_limit_and_256_is_a_fragment_error() -> None:
    one_per_datagram = OVERHEAD + BODY_HEADER_SIZE + look_size(1)
    assert len(fragment_plan(plan_of(255, 1), one_per_datagram)) == 255
    with pytest.raises(FragmentError):
        fragment_plan(plan_of(256, 1), one_per_datagram)


def test_reassembling_nothing_is_a_fragment_error() -> None:
    with pytest.raises(FragmentError):
        reassemble_plan(())


@pytest.mark.parametrize("name", ["experiment_id", "frame_id", "t_frame_us", "flags"])
def test_fragments_that_disagree_on_the_plan_header_are_refused(name: str) -> None:
    first, second, third = fragment_plan(plan_of(50, 7))
    other = replace(second, body=replace(second.body, **{name: getattr(second.body, name) + 1}))
    with pytest.raises(FragmentError):
        reassemble_plan((first, other, third))


def test_fragments_that_disagree_on_the_count_are_refused() -> None:
    first, second, third = fragment_plan(plan_of(50, 7))
    with pytest.raises(FragmentError):
        reassemble_plan((first, replace(second, frag_cnt=4), third))


def test_a_fragment_index_outside_its_count_is_refused() -> None:
    (only,) = fragment_plan(icd_02_body())
    with pytest.raises(FragmentError):
        reassemble_plan((replace(only, frag_idx=1),))
    with pytest.raises(FragmentError):
        reassemble_plan((replace(only, frag_idx=-1),))
