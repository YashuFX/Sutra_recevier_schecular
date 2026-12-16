"""The canonical bytes of a `FramePack` (P04 T2-07): fixed text, every field, order kept."""

from __future__ import annotations

import hashlib
import json

from tests.golden.tier2_fixture import FRAME_K, GT_T2_CONFIG, t2_01_demands

from srs.domain.tier2.canonical import canonical_form, canonical_json, pack_sha256
from srs.domain.tier2.model import Deferral, DeferReason, FramePack, LookClass, PlacedLook
from srs.domain.tier2.pack import pack_frame


def test_the_canonical_json_has_sorted_keys_no_spaces_and_the_fixed_text_of_each_value() -> None:
    pack = FramePack(
        7,
        53_530,
        (PlacedLook(2, 20, LookClass.TRACK, 53_630, 10_000, 3),),
        (Deferral(5, DeferReason.RX_LIMIT),),
        0,
    )
    assert canonical_json(pack) == (
        '{"carry_in_us":53530,"deferred":[{"look_id":5,"reason":"RX_LIMIT"}],"frame_k":7,'
        '"placed":[{"cls":"TRACK","dwell_us":10000,"look_id":2,"n_rx":3,"offset_us":53630,'
        '"task_id":20}],"spill_out_us":0}'
    )
    assert pack_sha256(pack) == hashlib.sha256(canonical_json(pack).encode("ascii")).hexdigest()


def test_the_form_round_trips_through_json_and_keeps_the_order_of_the_pack() -> None:
    pack = pack_frame(FRAME_K, t2_01_demands(), 0, GT_T2_CONFIG)
    form = canonical_form(pack)
    assert json.loads(canonical_json(pack)) == form
    assert [p["look_id"] for p in form["placed"]] == [1, 2, 3, 4, 6]
    assert [d["reason"] for d in form["deferred"]] == ["SEARCH_SHARE", "NO_ROOM"]


def test_a_different_pack_has_a_different_hash() -> None:
    first = pack_frame(FRAME_K, t2_01_demands(), 0, GT_T2_CONFIG)
    other = pack_frame(FRAME_K + 1, t2_01_demands(), 0, GT_T2_CONFIG)
    assert pack_sha256(first) != pack_sha256(other)
    assert pack_sha256(first) != pack_sha256(
        pack_frame(FRAME_K, t2_01_demands(), 100, GT_T2_CONFIG)
    )
