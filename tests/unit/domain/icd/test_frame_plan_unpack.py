"""`unpack_frame_plan_body`: the strict inverse of the body packer (P05 S2)."""

from __future__ import annotations

from dataclasses import replace

import pytest
from tests.fixtures.icd import icd_02_body, plan_of

from srs.domain.icd.errors import FragmentError, IcdFieldOutOfRange, LengthMismatch
from srs.domain.icd.frame_plan import (
    BODY_HEADER_SIZE,
    LOOK_FIXED_SIZE,
    pack_frame_plan_body,
    unpack_frame_plan_body,
)
from srs.domain.icd.messages import FramePlanFragment

N_LOOKS_AT = 16  # body header byte offsets: experiment 0, frame 4, t_frame 8, n_looks 16
FLAGS_AT, FRAG_IDX_AT, FRAG_CNT_AT = 17, 18, 19
N_RX_AT = BODY_HEADER_SIZE + 11  # look_id u32, task_id u32, class u8, waveform_id u16, then n_rx
TX_AZ_AT = BODY_HEADER_SIZE + 4 + 4 + 1 + 2 + 1 + 8 + 4  # after dwell_us
TX_EL_AT = TX_AZ_AT + 4


def _patched(raw: bytes, offset: int, value: bytes) -> bytes:
    return raw[:offset] + value + raw[offset + len(value) :]


def test_the_body_unpacks_to_the_fragment_that_packed_it() -> None:
    body = plan_of(5, 3)
    assert unpack_frame_plan_body(pack_frame_plan_body(body, 2, 4)) == FramePlanFragment(body, 2, 4)


def test_an_empty_plan_is_valid() -> None:
    body = replace(icd_02_body(), looks=())
    raw = pack_frame_plan_body(body)
    assert len(raw) == BODY_HEADER_SIZE
    assert unpack_frame_plan_body(raw) == FramePlanFragment(body, 0, 1)


def test_flags_are_carried_as_they_are() -> None:
    body = replace(icd_02_body(), flags=0xA5)
    assert unpack_frame_plan_body(pack_frame_plan_body(body)).body.flags == 0xA5


@pytest.mark.parametrize("cut", [1, 4, LOOK_FIXED_SIZE, LOOK_FIXED_SIZE + 4])
def test_a_truncated_body_is_a_length_mismatch(cut: int) -> None:
    raw = pack_frame_plan_body(icd_02_body())
    with pytest.raises(LengthMismatch):
        unpack_frame_plan_body(raw[:-cut])


def test_a_body_shorter_than_its_header_is_a_length_mismatch() -> None:
    for size in (0, 1, BODY_HEADER_SIZE - 1):
        with pytest.raises(LengthMismatch):
            unpack_frame_plan_body(bytes(size))


def test_trailing_bytes_are_a_length_mismatch() -> None:
    with pytest.raises(LengthMismatch):
        unpack_frame_plan_body(pack_frame_plan_body(icd_02_body()) + b"\x00")


def test_n_looks_that_disagrees_with_the_bytes_is_a_length_mismatch() -> None:
    raw = pack_frame_plan_body(icd_02_body())
    for n_looks in (0, 2):  # one look follows
        with pytest.raises(LengthMismatch):
            unpack_frame_plan_body(_patched(raw, N_LOOKS_AT, bytes([n_looks])))


def test_n_rx_that_disagrees_with_the_bytes_is_a_length_mismatch() -> None:
    raw = pack_frame_plan_body(icd_02_body())
    with pytest.raises(LengthMismatch):
        unpack_frame_plan_body(_patched(raw, N_RX_AT, bytes([2])))  # one entry follows


def test_n_rx_zero_is_refused() -> None:
    raw = pack_frame_plan_body(icd_02_body())[:-4]  # drop the single rx entry
    with pytest.raises(IcdFieldOutOfRange) as caught:
        unpack_frame_plan_body(_patched(raw, N_RX_AT, bytes([0])))
    assert caught.value.field == "n_rx"


@pytest.mark.parametrize(
    ("offset", "value", "field"),
    [
        (TX_AZ_AT, (360_000).to_bytes(4, "big"), "tx_az_mdeg"),
        (TX_AZ_AT, (-1).to_bytes(4, "big", signed=True), "tx_az_mdeg"),
        (TX_EL_AT, (90_001).to_bytes(4, "big"), "tx_el_mdeg"),
        (TX_EL_AT, (-90_001).to_bytes(4, "big", signed=True), "tx_el_mdeg"),
    ],
)
def test_a_tx_angle_outside_its_range_is_refused(offset: int, value: bytes, field: str) -> None:
    raw = pack_frame_plan_body(icd_02_body())
    with pytest.raises(IcdFieldOutOfRange) as caught:
        unpack_frame_plan_body(_patched(raw, offset, value))
    assert caught.value.field == field


@pytest.mark.parametrize(("idx", "cnt"), [(1, 1), (3, 3), (255, 2)])
def test_a_fragment_index_outside_its_count_is_a_fragment_error(idx: int, cnt: int) -> None:
    raw = pack_frame_plan_body(icd_02_body())
    raw = _patched(_patched(raw, FRAG_IDX_AT, bytes([idx])), FRAG_CNT_AT, bytes([cnt]))
    with pytest.raises(FragmentError):
        unpack_frame_plan_body(raw)


def test_a_fragment_count_of_zero_is_a_field_error() -> None:
    raw = _patched(pack_frame_plan_body(icd_02_body()), FRAG_CNT_AT, bytes([0]))
    with pytest.raises(IcdFieldOutOfRange) as caught:
        unpack_frame_plan_body(raw)
    assert caught.value.field == "frag_cnt"


@pytest.mark.parametrize(("idx", "cnt"), [(0, 0), (1, 1), (3, 3), (0, 256), (-1, 2)])
def test_the_packer_refuses_the_same_fragment_indices(idx: int, cnt: int) -> None:
    with pytest.raises((FragmentError, IcdFieldOutOfRange)):
        pack_frame_plan_body(icd_02_body(), idx, cnt)
