"""ICD-02: FRAME_PLAN vector. Golden source: GT_ICD.md (ICD-02).

A codec vector only, not compiler output (el 82.357 deg is outside the default fence, waveform 3
does not hold the 885 km gate end, dwell 20 000 is not n x PRI; DEC-029 / PC-P6). seq 8, timestamp
T0 - 200000; experiment 42, frame 0, t_frame T0, 1 look, flags 0, frag 0/1; look 1001, task 77,
class 1, waveform 3, n_rx 1, t_start T0, dwell 20000, az 102266, el 82357, gate 845000-885000, rx
(0, 0): the 86 bytes of the vector. The hex is copied exactly from GT_ICD.md.
"""

from __future__ import annotations

import hashlib

import pytest
from tests.fixtures.icd import (
    ICD_02_HEX,
    ICD_02_SEQ,
    ICD_02_TIMESTAMP_US,
    icd_02_body,
)

from srs.domain.icd.codec import HEADER_SIZE, TRAILER_SIZE, decode_datagram, encode_datagram
from srs.domain.icd.frame_plan import frame_plan_digest
from srs.domain.icd.messages import Datagram, FramePlanFragment

pytestmark = pytest.mark.gate("ICD-02")


def test_icd_02_the_plan_encodes_to_the_vector() -> None:
    datagram = Datagram(ICD_02_SEQ, ICD_02_TIMESTAMP_US, FramePlanFragment(icd_02_body(), 0, 1))
    raw = encode_datagram(datagram)
    assert raw.hex() == ICD_02_HEX
    assert len(raw) == 86


def test_icd_02_the_vector_decodes_to_the_plan() -> None:
    datagram = decode_datagram(bytes.fromhex(ICD_02_HEX))
    assert (datagram.seq, datagram.timestamp_us) == (ICD_02_SEQ, ICD_02_TIMESTAMP_US)
    assert datagram.message == FramePlanFragment(icd_02_body(), 0, 1)


def test_icd_02_the_digest_is_over_the_payload_of_the_vector() -> None:
    payload = bytes.fromhex(ICD_02_HEX)[HEADER_SIZE:-TRAILER_SIZE]
    assert frame_plan_digest(icd_02_body()) == hashlib.sha256(payload).hexdigest()
