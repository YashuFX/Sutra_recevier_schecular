"""P04 demo: the Tier 2 frame packer on the golden scenarios and the DEC-026 worked case.

Run: uv run python -I scripts/demo_p04_tier2.py     (exit 0 only if every golden value holds)

1. T2-01 as a timeline (offset, class, id) with the deferred list and the reasons.
2. The DEC-026 worked case over 3 frames: a 133 430 us look (10 x PRI 13 343, the 2000 km
   class) and a 20 000 us search look every frame; offsets, spill_out and carry_in, and the
   second long look deferred `SEARCH_SHARE` in frame k+1 and launched in frame k+2.
3. T2-03: a search look deferred 3 frames running is ranked cued in frame 4; and the DEC-027a
   no-starvation guard: a 66 720 us search look behind one 33 360 us track look per frame is
   placed at wait 6 (P04-R1-F01 case A).
4. T2-07: the T2-01 inputs shuffled give one sha256.
The expected values are copied from loop_dev_plan/golden_tests/GT_CORE.md and DEC-026. The
script lives in `scripts/` because ruff T20 bans `print` elsewhere (RULES R3.2).
"""

from __future__ import annotations

import random
import sys

from srs.core.settings import Settings
from srs.domain.orbit.waveform import dwell_us as table_dwell_us
from srs.domain.tier2.canonical import pack_sha256
from srs.domain.tier2.model import FramePack, LookClass, LookDemand, promoted_class
from srs.domain.tier2.pack import pack_frame
from srs.domain.tier2.sequence import next_ages, next_carry_in_us

# A dummy login: Settings needs one to exist, the demo never opens a connection.
SETTINGS = Settings.model_validate({"db_user": "demo", "db_password": "demo"})
CONFIG = SETTINGS.tier2_config()
TABLE = SETTINGS.waveform_table()
K = 1_000  # any frame: the golden deadlines are k + n
RECORDED_T2_07 = "b020c3e041c2fe44945d2e8b3283cb8ed30a30e26b61bfa1bbbaa7de7b0cf4c5"
LONG_CLASS_ID = 8  # the 1750-2000 km class of the default table
LONG_DWELL_US = 133_430  # DEC-023: 10 x PRI 13 343
SPILL_OUT_US = 53_530  # DEC-026 worked case

failures: list[str] = []


def check(label: str, ok: bool) -> None:
    print(f"  {'ok  ' if ok else 'FAIL'} {label}")
    if not ok:
        failures.append(label)


def look(
    look_id: int, cls: LookClass, dwell: int, deadline: int | None, age: int = 0
) -> LookDemand:
    return LookDemand(look_id, look_id, cls, dwell, deadline, 1, age)


def show(pack: FramePack, names: dict[int, str]) -> None:
    print(f"  frame {pack.frame_k}: carry_in {pack.carry_in_us}, spill_out {pack.spill_out_us}")
    for placed in pack.placed:
        end = placed.end_us
        print(
            f"    {placed.offset_us:>7} .. {end:>7}  {placed.cls.name:<7} {names[placed.look_id]}"
        )
    for deferral in pack.deferred:
        print(f"    deferred {names[deferral.look_id]}: {deferral.reason.value}")


def t2_01_demands() -> tuple[list[LookDemand], dict[int, str]]:
    names = ["F1", "T1", "T3", "T2", "C1", "S1", "S2"]
    rows = [
        (LookClass.CONFIRM, 10_000, K + 2),
        (LookClass.TRACK, 20_000, K + 2),
        (LookClass.TRACK, 20_000, K + 3),
        (LookClass.TRACK, 20_000, K + 4),
        (LookClass.CUED, 25_000, K + 2),
        (LookClass.SEARCH, 20_000, None),
        (LookClass.SEARCH, 20_000, None),
    ]
    demands = [look(n, cls, dwell, due) for n, (cls, dwell, due) in enumerate(rows, start=1)]
    return demands, dict(enumerate(names, start=1))


def demo_t2_01() -> list[LookDemand]:
    print("T2-01 packing order (frame 100 ms, share 0.20, guard 100 us)")
    demands, names = t2_01_demands()
    pack = pack_frame(K, demands, 0, CONFIG)
    show(pack, names)
    check(
        "placed F1 T1 T3 T2 S1 at 0 / 10100 / 30200 / 50300 / 70400",
        [(names[p.look_id], p.offset_us) for p in pack.placed]
        == [("F1", 0), ("T1", 10_100), ("T3", 30_200), ("T2", 50_300), ("S1", 70_400)],
    )
    check(
        "C1 SEARCH_SHARE, S2 NO_ROOM, spill 0",
        [(names[d.look_id], d.reason.value) for d in pack.deferred]
        == [("C1", "SEARCH_SHARE"), ("S2", "NO_ROOM")]
        and pack.spill_out_us == 0,
    )
    return demands


def three_frames(long_us: int) -> tuple[FramePack, FramePack, FramePack]:
    """Frames k, k+1, k+2 of the worked case; the carry-in is the previous spill_out."""
    search = LookClass.SEARCH
    k = pack_frame(
        0, [look(1, LookClass.TRACK, long_us, 5), look(91, search, 20_000, None)], 0, CONFIG
    )
    k1 = pack_frame(
        1,
        [look(2, LookClass.TRACK, long_us, 6), look(92, search, 20_000, None)],
        next_carry_in_us(k),
        CONFIG,
    )
    k2 = pack_frame(
        2,
        [look(2, LookClass.TRACK, long_us, 6, age=1), look(93, search, 20_000, None)],
        next_carry_in_us(k1),
        CONFIG,
    )
    return k, k1, k2


def demo_dec_026() -> None:
    long_us = table_dwell_us(LONG_CLASS_ID, 10, TABLE)
    print(f"DEC-026 worked case: a {long_us} us look + a 20000 us search look, 3 frames")
    check("the 2000 km class dwell is 133430 us", long_us == LONG_DWELL_US)
    names = {1: "L1", 2: "L2", 91: "S", 92: "S", 93: "S"}
    k, k1, k2 = three_frames(long_us)
    for pack in (k, k1, k2):
        show(pack, names)
    check(
        "k: search 0, long look 20100, spill_out 53530",
        [(p.look_id, p.offset_us) for p in k.placed] == [(91, 0), (1, 20_100)]
        and k.spill_out_us == SPILL_OUT_US,
    )
    check(
        "k+1: carry 53530, first look 53630, L2 SEARCH_SHARE",
        k1.carry_in_us == SPILL_OUT_US
        and [(p.look_id, p.offset_us) for p in k1.placed] == [(92, 53_630)]
        and [(d.look_id, d.reason.value) for d in k1.deferred] == [(2, "SEARCH_SHARE")],
    )
    check(
        "k+2: carry 0, L2 launches at 20100 again",
        k2.carry_in_us == 0
        and [(p.look_id, p.offset_us) for p in k2.placed] == [(93, 0), (2, 20_100)],
    )


def demo_t2_03() -> None:
    print("T2-03 aging: a search look deferred NO_ROOM in 3 frames running")
    queue: tuple[LookDemand, ...] = (look(9, LookClass.SEARCH, 20_000, None),)
    for frame in range(3):
        tracks = [look(10 * frame + n, LookClass.TRACK, 20_000, 1) for n in range(1, 5)]
        offered = (*tracks, *queue)
        pack = pack_frame(frame, offered, 0, CONFIG)
        print(
            f"  frame {frame + 1}: search look age {queue[0].age}, deferred "
            f"{[(d.look_id, d.reason.value) for d in pack.deferred]}"
        )
        queue = next_ages(pack, offered)
    rank = promoted_class(queue[0].cls, queue[0].age, CONFIG.age_promote)
    print(f"  frame 4: age {queue[0].age}, ranked {rank.name}, class {queue[0].cls.name}")
    check(
        "ranked CUED in frame 4, still a SEARCH look",
        rank is LookClass.CUED and queue[0].cls is LookClass.SEARCH,
    )


def demo_starvation_guard() -> None:
    print("DEC-027a guard: search 66 720 us behind one 33 360 us track look per frame (case A)")
    carry = 0
    queue: tuple[LookDemand, ...] = (look(1, LookClass.SEARCH, 66_720, None),)
    placed_at = None
    for frame in range(12):
        offered = (*queue, look(100 + frame, LookClass.TRACK, 33_360, frame))
        pack = pack_frame(frame, offered, carry, CONFIG)
        if any(p.look_id == 1 for p in pack.placed):
            placed_at = (frame, next(p.offset_us for p in pack.placed if p.look_id == 1))
            break
        queue, carry = next_ages(pack, offered), next_carry_in_us(pack)
    print(f"  placed at (wait, offset) = {placed_at}; starve_age {CONFIG.starve_age}")
    check("placed at wait 6 = starve_age, at offset 0", placed_at == (CONFIG.starve_age, 0))


def demo_t2_07(demands: list[LookDemand]) -> None:
    print("T2-07 determinism: the T2-01 inputs in 3 shuffled orders")
    digests = []
    for seed in (1, 2, 3):
        shuffled = list(demands)
        random.Random(seed).shuffle(shuffled)  # noqa: S311 -- seeded shuffle, not security
        digests.append(pack_sha256(pack_frame(K, shuffled, 0, CONFIG)))
    print(f"  sha256 {digests[0]}")
    check("one sha256, the recorded value", set(digests) == {RECORDED_T2_07})


def main() -> int:
    demands = demo_t2_01()
    demo_dec_026()
    demo_t2_03()
    demo_starvation_guard()
    demo_t2_07(demands)
    print(f"\n{'FAIL: ' + ', '.join(failures) if failures else 'P04 demo: every golden value ok'}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
