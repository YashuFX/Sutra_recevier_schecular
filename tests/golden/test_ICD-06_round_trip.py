"""ICD-06: round trip. Golden source: GT_ICD.md (ICD-06).

Hypothesis: random valid messages of every type (field ranges in `tests/fixtures/icd_strategies.py`,
P05 D13) satisfy `decode(encode(m)) == m` and `encode(decode(b)) == b`.
"""

from __future__ import annotations

from typing import Any

import pytest
from hypothesis import given, settings
from tests.fixtures import icd_strategies as gen

from srs.domain.icd.codec import MsgType, decode_datagram, encode_datagram
from srs.domain.icd.messages import Datagram

pytestmark = pytest.mark.gate("ICD-06")


@settings(max_examples=500, deadline=None)
@given(datagram=gen.datagrams)
def test_icd_06_decode_of_encode_is_the_message(datagram: Datagram) -> None:
    assert decode_datagram(encode_datagram(datagram)) == datagram


@settings(max_examples=500, deadline=None)
@given(datagram=gen.datagrams)
def test_icd_06_encode_of_decode_is_the_bytes(datagram: Datagram) -> None:
    raw = encode_datagram(datagram)
    assert encode_datagram(decode_datagram(raw)) == raw


@pytest.mark.parametrize("msg_type", list(MsgType), ids=lambda t: t.name)
def test_icd_06_every_type_round_trips_on_its_own(msg_type: MsgType) -> None:
    @settings(max_examples=100, deadline=None)
    @given(message=gen.BY_TYPE[msg_type], seq=gen.U32, ts=gen.I64)
    def check(message: Any, seq: int, ts: int) -> None:
        raw = encode_datagram(Datagram(seq, ts, message))
        assert raw[3] == msg_type  # the type byte is the one the type table names
        decoded = decode_datagram(raw)
        assert decoded == Datagram(seq, ts, message)
        assert encode_datagram(decoded) == raw

    check()
