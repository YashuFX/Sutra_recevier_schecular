"""CMP-01: `look_id` determinism. Golden source: GT_CORE.md (CMP-01).

The same (experiment, frame, order) gives the same look_id in 2 processes (`PYTHONHASHSEED` 0 and
1); a different order gives a different id; no collision over 10^6 generated ids. The ids are
`(frame mod 2^24) * 256 + order` (DEC-028): a bijection, so "no collision" is structural as well
as counted: 7 143 frames x 140 orders = 1 000 020 ids, every one decodable back to its pair. A
`frame_id` of 2^24 or more wraps (documented, DEC-028 / DEC-030); an order of 256 is a typed error.
"""

from __future__ import annotations

import os
import subprocess
import sys

import pytest
from tests.golden.compiler_fixture import cmp_01_ids
from tests.golden.conftest import REPO_ROOT

from srs.domain.compiler.errors import LookOrderOverflow
from srs.domain.compiler.identity import FRAME_ID_BITS, wire_look_id

pytestmark = pytest.mark.gate("CMP-01")

FRAMES, ORDERS = 7_143, 140  # 1 000 020 ids: the golden's 10^6, over a whole 100 ms-frame window
PRINT_IDS = "from tests.golden.compiler_fixture import cmp_01_ids; print(*cmp_01_ids())"


def _ids_in_new_process(hash_seed: int) -> list[int]:
    env = {**os.environ, "PYTHONHASHSEED": str(hash_seed)}
    done = subprocess.run(  # noqa: S603 -- our own interpreter and a fixed program text
        [sys.executable, "-c", PRINT_IDS],
        cwd=REPO_ROOT,
        env=env,
        capture_output=True,
        text=True,
        check=True,
        timeout=60,
    )
    return [int(token) for token in done.stdout.split()]


def test_cmp_01_the_same_triple_gives_the_same_id_in_two_processes() -> None:
    here = cmp_01_ids()
    assert _ids_in_new_process(0) == here
    assert _ids_in_new_process(1) == here
    # compiled ids: frame 1000, orders 0..4; then direct (frame, order) pairs
    assert here[:5] == [1000 * 256 + order for order in range(5)]
    assert here[5:8] == [0, 1, 139]  # frame 0: look id 0 is valid (DEC-029 rule 4)


def test_cmp_01_a_different_order_gives_a_different_id() -> None:
    assert len({wire_look_id(1000, order) for order in range(256)}) == 256


def test_cmp_01_no_collision_over_a_million_ids_and_each_decodes_back() -> None:
    mask = (1 << FRAME_ID_BITS) - 1
    ids = [wire_look_id(frame, order) for frame in range(FRAMES) for order in range(ORDERS)]
    assert len(ids) == 1_000_020
    assert len(set(ids)) == len(ids)
    assert all(
        (look_id >> 8, look_id & 0xFF) == (frame & mask, order)
        for look_id, (frame, order) in zip(
            ids, ((f, o) for f in range(FRAMES) for o in range(ORDERS)), strict=True
        )
    )
    assert max(ids) <= 0xFFFF_FFFF


def test_cmp_01_the_documented_wrap_after_2_pow_24_frames_and_the_order_limit() -> None:
    wrap = 1 << FRAME_ID_BITS
    assert wire_look_id(wrap + 3, 9) == wire_look_id(3, 9)
    assert wire_look_id(wrap - 1, 255) == 0xFFFF_FFFF
    with pytest.raises(LookOrderOverflow):
        wire_look_id(0, 256)
