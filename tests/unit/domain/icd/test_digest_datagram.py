"""D12 at datagram level: the plan digest ignores `seq`, `timestamp_us`, `frag_idx`, `frag_cnt`.

S1 showed it structurally (the digested value has no such field). Here the plan really goes
through the codec: encoded with different header fields and fragmented differently, decoded and
reassembled, the digest is the one of the original plan; a change in any body field moves it.
The wire bytes do differ between the variants, so the equality is not vacuous.
"""

from __future__ import annotations

import hashlib
from dataclasses import replace

import pytest
from tests.fixtures.icd import icd_02_body, plan_of

from srs.domain.icd.codec import decode_datagram, encode_datagram
from srs.domain.icd.fragment import fragment_plan, reassemble_plan
from srs.domain.icd.frame_plan import frame_plan_digest
from srs.domain.icd.messages import Datagram, FramePlanBody, FramePlanFragment


def _through_the_wire(
    plan: FramePlanBody, seq: int, timestamp_us: int, mtu: int = 1472
) -> tuple[list[bytes], FramePlanBody]:
    """The plan sent as datagrams with header fields (seq + i, timestamp_us + i), then received."""
    sent = [
        encode_datagram(Datagram(seq + i, timestamp_us + i, fragment))
        for i, fragment in enumerate(fragment_plan(plan, mtu))
    ]
    received = [decode_datagram(raw).message for raw in sent]
    fragments = [m for m in received if isinstance(m, FramePlanFragment)]
    assert len(fragments) == len(sent)
    return sent, reassemble_plan(fragments)


@pytest.mark.parametrize(
    ("seq", "timestamp_us"),
    [(0, 0), (8, 1_793_873_099_800_000), (0xFFFF_FFFF, -1), (123_456, 1 << 62)],
)
def test_the_digest_ignores_seq_and_timestamp(seq: int, timestamp_us: int) -> None:
    plan = icd_02_body()
    sent, received = _through_the_wire(plan, seq, timestamp_us)
    assert frame_plan_digest(received) == frame_plan_digest(plan)
    reference, _ = _through_the_wire(plan, 8, 1_793_873_099_800_000)
    if (seq, timestamp_us) != (8, 1_793_873_099_800_000):
        assert sent != reference  # the datagrams differ, the digest does not


def test_the_seq_and_timestamp_only_change_the_header_bytes() -> None:
    plan = icd_02_body()
    first, _ = _through_the_wire(plan, 1, 100)
    second, _ = _through_the_wire(plan, 2, 200)
    assert first[0][18:-4] == second[0][18:-4]  # the payload is the same bytes
    assert first[0][4:18] != second[0][4:18]  # seq and timestamp differ
    assert first[0][-4:] != second[0][-4:]  # so does the CRC that covers them


@pytest.mark.parametrize("mtu", [1472, 1000, 700, 300])
def test_the_digest_ignores_frag_idx_and_frag_cnt(mtu: int) -> None:
    plan = plan_of(50, 7)
    sent, received = _through_the_wire(plan, 10, 20, mtu)
    assert len(sent) == len(fragment_plan(plan, mtu))
    assert frame_plan_digest(received) == frame_plan_digest(plan)


def test_different_mtus_give_different_fragments_and_one_digest() -> None:
    plan = plan_of(50, 7)
    counts = {mtu: len(fragment_plan(plan, mtu)) for mtu in (1472, 1000, 700, 300)}
    assert len(set(counts.values())) == len(counts)
    digests = {frame_plan_digest(_through_the_wire(plan, 1, 1, mtu)[1]) for mtu in counts}
    assert digests == {frame_plan_digest(plan)}


def test_the_digest_of_a_resend_is_the_digest_of_the_first_send() -> None:
    """The 30 ms resend (P08) repeats the plan with a later seq and timestamp."""
    plan = plan_of(30, 3)
    _, first = _through_the_wire(plan, 100, 1_000_000)
    _, resend = _through_the_wire(plan, 101, 1_030_000)
    assert frame_plan_digest(first) == frame_plan_digest(resend)


def test_the_digest_is_not_the_hash_of_a_datagram() -> None:
    sent, received = _through_the_wire(icd_02_body(), 8, 9)
    assert frame_plan_digest(received) != hashlib.sha256(sent[0]).hexdigest()


_BODY_FIELDS = ("experiment_id", "frame_id", "t_frame_us", "flags")
_LOOK_FIELDS = (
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
)


@pytest.mark.parametrize("name", _BODY_FIELDS)
def test_the_digest_moves_with_each_body_header_field_after_the_wire(name: str) -> None:
    plan = plan_of(3, 2)
    changed = replace(plan, **{name: getattr(plan, name) + 1})
    assert frame_plan_digest(_through_the_wire(changed, 1, 1)[1]) != frame_plan_digest(
        _through_the_wire(plan, 1, 1)[1]
    )


@pytest.mark.parametrize("name", _LOOK_FIELDS)
def test_the_digest_moves_with_each_look_field_after_the_wire(name: str) -> None:
    plan = plan_of(3, 2)
    middle = replace(plan.looks[1], **{name: getattr(plan.looks[1], name) + 1})
    changed = replace(plan, looks=(plan.looks[0], middle, plan.looks[2]))
    assert frame_plan_digest(_through_the_wire(changed, 1, 1)[1]) != frame_plan_digest(
        _through_the_wire(plan, 1, 1)[1]
    )


def test_the_digest_moves_with_an_rx_entry_after_the_wire() -> None:
    plan = plan_of(2, 2)
    look = plan.looks[0]
    changed_rx = (replace(look.rx[0], az_off_mdeg=look.rx[0].az_off_mdeg + 1), look.rx[1])
    changed = replace(plan, looks=(replace(look, rx=changed_rx), plan.looks[1]))
    assert frame_plan_digest(_through_the_wire(changed, 1, 1)[1]) != frame_plan_digest(
        _through_the_wire(plan, 1, 1)[1]
    )
