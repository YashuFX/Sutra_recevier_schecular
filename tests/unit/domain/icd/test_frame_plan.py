"""The FRAME_PLAN body packer: layout against ICD-02, range checks, the digest (P05 S1, D8, D12).

The ICD-02 hex is copied exactly from `loop_dev_plan/golden_tests/GT_ICD.md` (never edit it). It
is a codec vector, not a compiler output (PC-P6): the 18 B message header and the CRC trailer
belong to the codec (S2); here the **payload** (bytes 18 .. -4) is compared to the body packer,
which is what the digest covers.
"""

from __future__ import annotations

import hashlib
from dataclasses import fields, replace
from typing import Any

import pytest

from srs.domain.icd.errors import IcdFieldOutOfRange
from srs.domain.icd.frame_plan import (
    BODY_HEADER_SIZE,
    LOOK_FIXED_SIZE,
    RX_ENTRY_SIZE,
    frame_plan_digest,
    pack_frame_plan_body,
)
from srs.domain.icd.messages import FramePlanBody, PlanLook, RxEntry

T0_US = 1_793_873_100_000_000
ICD_02_HEX = (
    "a55a03110000000800065f84a0e2bdc000400000002a0000000000065f84a0e5cb0001000001000003e90000004d"
    "0100030100065f84a0e5cb0000004e2000018f7a000141b5000ce4c8000d810800000000971bc05b"
)
HEADER_BYTES, TRAILER_BYTES = 18, 4  # GT_ICD: sync .. payload_len, and the crc32


def icd_02_body() -> FramePlanBody:
    look = PlanLook(
        look_id=1001,
        task_id=77,
        class_id=1,
        waveform_id=3,
        t_start_us=T0_US,
        dwell_us=20_000,
        tx_az_mdeg=102_266,
        tx_el_mdeg=82_357,
        gate_start_m=845_000,
        gate_end_m=885_000,
        rx=(RxEntry(0, 0),),
    )
    return FramePlanBody(42, 0, T0_US, (look,), 0)


def test_the_sizes_are_those_of_gt_icd() -> None:
    assert (BODY_HEADER_SIZE, LOOK_FIXED_SIZE, RX_ENTRY_SIZE) == (20, 40, 4)


def test_the_body_packer_gives_the_payload_of_the_icd_02_vector() -> None:
    vector = bytes.fromhex(ICD_02_HEX)
    assert len(vector) == 86
    payload = vector[HEADER_BYTES:-TRAILER_BYTES]
    assert pack_frame_plan_body(icd_02_body()) == payload
    assert len(payload) == 64  # 20 + 40 + 4 x 1


def test_the_digest_is_the_sha256_of_the_unfragmented_body_bytes() -> None:
    body = icd_02_body()
    payload = bytes.fromhex(ICD_02_HEX)[HEADER_BYTES:-TRAILER_BYTES]
    assert frame_plan_digest(body) == hashlib.sha256(payload).hexdigest()


def test_fragment_indices_change_the_bytes_but_never_the_digest() -> None:
    """D12: frag_idx / frag_cnt are body-header bytes of a datagram, not inputs of the digest."""
    body = icd_02_body()
    whole = pack_frame_plan_body(body)
    split = pack_frame_plan_body(body, frag_idx=2, frag_cnt=3)
    assert split != whole
    assert split[:-44] != whole[:-44]  # the body header changed ...
    assert split[-44:] == whole[-44:]  # ... and nothing after it
    assert frame_plan_digest(body) == hashlib.sha256(whole).hexdigest()


def test_the_body_has_no_header_or_fragment_field_for_the_digest_to_depend_on() -> None:
    """D12: `seq`, `timestamp_us`, `frag_idx`, `frag_cnt` are not fields of the digested value."""
    names = {field.name for field in fields(FramePlanBody)}
    assert names == {"experiment_id", "frame_id", "t_frame_us", "looks", "flags"}
    assert not names & {"seq", "timestamp_us", "frag_idx", "frag_cnt"}


def _bumped[T](obj: T, name: str) -> T:
    """`obj` with its integer field `name` increased by one."""
    changes: dict[str, Any] = {name: getattr(obj, name) + 1}
    return replace(obj, **changes)  # type: ignore[type-var]  # T is always a dataclass here


def _variants(body: FramePlanBody) -> dict[str, FramePlanBody]:
    """Every body field changed by one: the digest must move for each (D12)."""
    look = body.looks[0]
    other = body.looks[1]
    out: dict[str, FramePlanBody] = {}
    for name in ("experiment_id", "frame_id", "t_frame_us", "flags"):
        out[name] = _bumped(body, name)
    for name in (
        "look_id",
        "task_id",
        "class_id",
        "waveform_id",
        "t_start_us",
        "dwell_us",
        "tx_az_mdeg",
        "tx_el_mdeg",
        "gate_start_m",
        "gate_end_m",
    ):
        out[f"look0.{name}"] = replace(body, looks=(_bumped(look, name), other))
        out[f"look1.{name}"] = replace(body, looks=(look, _bumped(other, name)))
    rx = look.rx
    out["rx.az_off"] = replace(
        body,
        looks=(
            replace(look, rx=(replace(rx[0], az_off_mdeg=rx[0].az_off_mdeg + 1), *rx[1:])),
            other,
        ),
    )
    out["rx.el_off"] = replace(
        body,
        looks=(replace(look, rx=(rx[0], replace(rx[1], el_off_mdeg=rx[1].el_off_mdeg + 1))), other),
    )
    out["rx.count"] = replace(body, looks=(replace(look, rx=(*rx, RxEntry(5, 5))), other))
    out["looks.order"] = replace(body, looks=(other, look))
    out["looks.count"] = replace(body, looks=(look,))
    return out


def test_the_digest_changes_when_any_body_field_changes() -> None:
    base_look = icd_02_body().looks[0]
    first = replace(base_look, rx=(RxEntry(0, 0), RxEntry(100, -200)))
    second = replace(first, look_id=1002, task_id=78, class_id=2, t_start_us=T0_US + 20_100)
    body = replace(icd_02_body(), looks=(first, second))
    base = frame_plan_digest(body)
    variants = _variants(body)
    assert len(variants) == 4 + 20 + 5
    for name, variant in variants.items():
        assert frame_plan_digest(variant) != base, name
    assert len({frame_plan_digest(v) for v in variants.values()}) == len(variants)  # all distinct


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("look_id", 1 << 32),
        ("look_id", -1),
        ("task_id", 1 << 32),
        ("class_id", 256),
        ("waveform_id", 1 << 16),
        ("dwell_us", 1 << 32),
        ("tx_az_mdeg", 360_000),
        ("tx_az_mdeg", -1),
        ("tx_el_mdeg", 90_001),
        ("tx_el_mdeg", -90_001),
        ("gate_start_m", -1),
        ("gate_end_m", 1 << 32),
        ("t_start_us", 1 << 63),
    ],
)
def test_a_look_field_outside_its_wire_type_is_a_typed_error_not_a_wrap(
    field: str, value: int
) -> None:
    body = icd_02_body()
    changes: dict[str, Any] = {field: value}
    bad = replace(body, looks=(replace(body.looks[0], **changes),))
    with pytest.raises(IcdFieldOutOfRange) as raised:
        pack_frame_plan_body(bad)
    assert raised.value.value == value


@pytest.mark.parametrize("offset", [-(1 << 15) - 1, 1 << 15])
def test_an_rx_offset_outside_an_i16_is_a_typed_error(offset: int) -> None:
    body = icd_02_body()
    look = replace(body.looks[0], rx=(RxEntry(offset, 0),))
    with pytest.raises(IcdFieldOutOfRange):
        pack_frame_plan_body(replace(body, looks=(look,)))


def test_a_look_with_no_rx_entry_is_refused() -> None:
    body = icd_02_body()
    with pytest.raises(IcdFieldOutOfRange) as raised:
        pack_frame_plan_body(replace(body, looks=(replace(body.looks[0], rx=()),)))
    assert raised.value.field == "n_rx"


@pytest.mark.parametrize(
    ("name", "value"), [("experiment_id", 1 << 32), ("frame_id", -1), ("flags", 256)]
)
def test_a_header_field_outside_its_wire_type_is_a_typed_error(name: str, value: int) -> None:
    changes: dict[str, Any] = {name: value}
    with pytest.raises(IcdFieldOutOfRange):
        pack_frame_plan_body(replace(icd_02_body(), **changes))


def test_a_plan_of_256_looks_does_not_fit_the_u8_look_count() -> None:
    look = icd_02_body().looks[0]
    full = replace(icd_02_body(), looks=(look,) * 255)
    assert len(pack_frame_plan_body(full)) == 20 + 255 * 44
    with pytest.raises(IcdFieldOutOfRange) as raised:
        pack_frame_plan_body(replace(full, looks=(look,) * 256))
    assert raised.value.field == "n_looks"
