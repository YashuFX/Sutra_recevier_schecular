"""The Tier 2 configuration header of GT_CORE.md, copied exactly (RULES R5.2): never edit a value.

Source: loop_dev_plan/golden_tests/GT_CORE.md, Tier 2 (P04): frame 100000 us, `search_min_share`
0.20, `switch_guard_us` 100, `max_rx_per_frame` 140 (open question B2/B3); `age_promote` 3 and
`max_spill_per_frame` 1 are the DEC-027 / DEC-026 defaults. The golden looks are named (F1, T1,
...); the names are mapped to ids in the order the golden table lists them. Test configuration
only: the product reads `Settings.tier2_config()`.
"""

from __future__ import annotations

from srs.domain.tier2.config import Tier2Config
from srs.domain.tier2.model import LookClass, LookDemand, PlacedLook

GT_T2_CONFIG = Tier2Config(
    frame_us=100_000,
    search_min_share=0.20,
    switch_guard_us=100,
    age_promote=3,
    max_rx_per_frame=140,
    max_spill_per_frame=1,
)
FRAME_K = 1_000  # any frame: deadlines below are written as k + n


def look(
    name_to_id: dict[str, int],
    name: str,
    cls: LookClass,
    dwell_us: int,
    deadline_frame: int | None = None,
    n_rx: int = 1,
) -> LookDemand:
    """One golden look; `deadline_frame` is `k + n` for the golden's "k+n"."""
    look_id = name_to_id[name]
    return LookDemand(look_id, look_id, cls, dwell_us, deadline_frame, n_rx)


def ids_of(names: list[str]) -> dict[str, int]:
    """Ids 1.. in the order of `names`: ties break by id, so the order is the golden's."""
    return {name: index for index, name in enumerate(names, start=1)}


def offsets_by_name(placed: tuple[PlacedLook, ...], ids: dict[str, int]) -> dict[str, int]:
    by_id = {look_id: name for name, look_id in ids.items()}
    return {by_id[p.look_id]: p.offset_us for p in placed}


T2_01_NAMES = ["F1", "T1", "T3", "T2", "C1", "S1", "S2"]


def t2_01_demands(names: list[str] | None = None) -> list[LookDemand]:
    """The seven looks of GT_CORE T2-01 (T2-02 passes the names without S1 and S2).

    F1 confirm 10000 k+2 / T1 track 20000 k+2 / T3 track 20000 k+3 / T2 track 20000 k+4 /
    C1 cued 25000 k+2 / S1, S2 search 20000.
    """
    ids, k = ids_of(T2_01_NAMES), FRAME_K
    table = [
        look(ids, "F1", LookClass.CONFIRM, 10_000, k + 2),
        look(ids, "T1", LookClass.TRACK, 20_000, k + 2),
        look(ids, "T3", LookClass.TRACK, 20_000, k + 3),
        look(ids, "T2", LookClass.TRACK, 20_000, k + 4),
        look(ids, "C1", LookClass.CUED, 25_000, k + 2),
        look(ids, "S1", LookClass.SEARCH, 20_000),
        look(ids, "S2", LookClass.SEARCH, 20_000),
    ]
    wanted = T2_01_NAMES if names is None else names
    return [d for name, d in zip(T2_01_NAMES, table, strict=True) if name in wanted]


def t2_07_hashes() -> list[str]:
    """T2-07: the sha256 of the `FramePack` of the T2-01 inputs in three shuffled orders.

    The shuffles come from seeded `random.Random` instances, so every process builds the same
    three orders; `PYTHONHASHSEED` must not change the hashes (set iteration, dict order).
    """
    import random

    from srs.domain.tier2.canonical import pack_sha256
    from srs.domain.tier2.pack import pack_frame

    demands = t2_01_demands()
    hashes = []
    for seed in (1, 2, 3):
        shuffled = list(demands)
        random.Random(seed).shuffle(shuffled)  # noqa: S311 -- seeded shuffle, not security
        hashes.append(pack_sha256(pack_frame(FRAME_K, shuffled, 0, GT_T2_CONFIG)))
    return hashes
