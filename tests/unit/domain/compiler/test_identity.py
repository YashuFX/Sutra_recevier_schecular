"""Wire identities: look_id and task_id (P05 D5, DEC-028, DEC-029 rule 4).

CMP-01 (the golden) lives in `tests/golden/test_CMP-01_look_id.py`; these are the unit cases.
"""

from __future__ import annotations

import pytest

from srs.domain.compiler.errors import CompileInputInvalid, LookOrderOverflow
from srs.domain.compiler.identity import FRAME_ID_BITS, wire_look_id, wire_task_id
from srs.domain.tier1.candidates import task_id_of
from srs.domain.tier2.model import LookClass

TRACK = LookClass.TRACK


def test_the_look_id_is_frame_times_256_plus_order() -> None:
    assert wire_look_id(1000, 3) == 1000 * 256 + 3
    assert wire_look_id(0, 0) == 0  # DEC-029 rule 4: look id 0 is valid
    assert wire_look_id(0, 255) == 255


def test_a_look_placed_three_frames_later_gets_that_frames_id() -> None:
    assert wire_look_id(1003, 4) - wire_look_id(1000, 4) == 3 * 256


def test_the_frame_part_wraps_after_2_pow_24_frames() -> None:
    wrap = 1 << FRAME_ID_BITS
    assert wire_look_id(wrap, 5) == wire_look_id(0, 5)
    assert wire_look_id(wrap + 7, 0) == wire_look_id(7, 0)
    assert wire_look_id(wrap - 1, 255) == 0xFFFF_FFFF  # the last id fits the u32


@pytest.mark.parametrize("order", [256, 257, 1000])
def test_an_order_of_256_or_more_is_a_typed_error_not_a_colliding_id(order: int) -> None:
    with pytest.raises(LookOrderOverflow) as raised:
        wire_look_id(5, order)
    assert raised.value.order == order


@pytest.mark.parametrize(("frame", "order"), [(-1, 0), (0, -1)])
def test_a_negative_frame_or_order_is_refused(frame: int, order: int) -> None:
    with pytest.raises((CompileInputInvalid, LookOrderOverflow)):
        wire_look_id(frame, order)


@pytest.mark.parametrize(
    ("task_id", "expected"),
    [
        (77, 77),  # ICD-02
        (0, 0),  # no task
        (0xFFFF_FFFF, 0xFFFF_FFFF),
        (1 << 32, 0xFFFF_FFFF),  # non-zero id whose low 32 bits are 0 must not read "no task"
        ((1 << 32) + 5, 5),
        (3 << 32, 0xFFFF_FFFF),
        ((1 << 63) - 1, 0xFFFF_FFFF),  # a 63-bit id: low 32 bits
    ],
)
def test_the_wire_task_id_is_the_low_32_bits_never_zero_for_a_task(
    task_id: int, expected: int
) -> None:
    assert wire_task_id(task_id, TRACK) == expected


def test_a_63_bit_tier1_task_id_keeps_its_low_32_bits() -> None:
    task_id = task_id_of(25544, 1_793_873_100_000_000)
    assert task_id.bit_length() <= 63
    low = task_id & 0xFFFF_FFFF
    assert wire_task_id(task_id, TRACK) == (low or 0xFFFF_FFFF)


@pytest.mark.parametrize("cls", list(LookClass))
def test_a_search_look_has_no_task_whatever_the_id(cls: LookClass) -> None:
    expected = 0 if cls is LookClass.SEARCH else 77
    assert wire_task_id(77, cls) == expected


def test_a_negative_task_id_is_a_typed_error_naming_the_demand() -> None:
    with pytest.raises(CompileInputInvalid) as raised:
        wire_task_id(-1, TRACK, demand_id=9)
    assert raised.value.demand_id == 9
