"""`pack_frame`: fill one frame with looks, as DEC-026 plus the DEC-027a guard (P04 T2, R1 FIX).

Ported in idea only from Sutra `event_planner/dwell_scheduler.py` (SUTRA = suTra_simulation, HEAD
eec7469, READ-ONLY, EVT-04; RULES R1.6, N-C7): the EDF key (earliest deadline first) and the
utilisation reporting. Sutra's function is a multi-beam heap scheduler; classes, the search
share, aging and spill are new here, and the walk below is not a port of it.

Symbols. F = `frame_us`, g = `switch_guard_us`, s = `search_min_share`, C = floor((1 - s) F) (80000
us at the defaults). *Search present* = the frame's input holds at least one search demand.

Rules (DEC-026, numbered as there):
1. **Share.** With search present, the non-search dwell transmitted inside [0, F) is at most C:
   the carry-in + every non-search look placed + the in-frame part (F - start) of the spill look.
   Guards and search dwell are not counted. It is a cap on non-search time, not a guarantee that
   search is placed. Without search present there is no cap (K = F).
2. **A search look never spills**, never takes the spill slot, and ends <= F - g.
3. **One spill look per frame**, always last in time. Eligible: a non-search look of dwell > C with
   search present (it can never be placed whole), or a non-search look that would end after F with
   no search present. A look of dwell <= C never spills while search is present.
4. **Walk.** Order by (class promoted by age, deadline frame, age descending, look id); a demand
   without a deadline sorts after the dated ones of its rank. Every deferral is **skip-and-
   continue** (T2-01 places S1 after deferring C1); once the spill look is chosen nothing
   non-search is placed any more (T2-05: C is `NO_ROOM`) and only search looks are placed, in
   front of it. Per demand the first failing test is the reason: `RX_LIMIT`, then `NO_ROOM`
   (spill chosen), then the spill / share tests, then `NO_ROOM` (no room).
   **No-starvation guard (DEC-027a).** A demand is *starved* when its age is at least
   `starve_age` = 2 x `age_promote` and it can be placed whole (any search look, or a non-search
   look of dwell <= C; a long look is never guarded). A CONFIRM demand of age 0 whose deadline
   frame is the current frame or earlier is *protected* (the last chance of its M-of-N window).
   When something is starved the walk order is protected, then starved (oldest first, then the
   key above), then the rest in the key order; otherwise the order above, bit for bit. Only the
   order changes: every per-demand test is the same, so a starved look is placed at offset 0
   whenever the carry-in is 0 and nothing protected stands in front of it.
5. **Invariants** (typed error if broken): spill_out <= C, in-frame non-search <= K, a spill look
   starts inside the frame. The spill look starts at max(cursor, F - (K - n)), the earliest start
   the share allows, so the spill is the least it can be.
6. **Boundary guard.** A look that does not spill ends <= F - g.
7. **Placeable limit.** A non-search look with dwell + g > 2C and a search look with dwell
   > F - g can never be placed: `PackInputInvalid`.

The carry-in of frame k+1 is the `spill_out_us` of frame k; it is charged in the frame where it is
transmitted, once. The spill look's n_rx counts in frame k (ASSUMPTION, B2/B3).
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field

from srs.domain.tier2.config import SPILL_LOOKS_PER_CAP_WINDOW, Tier2Config
from srs.domain.tier2.errors import PackInputInvalid, PackInvariantError
from srs.domain.tier2.model import (
    Deferral,
    DeferReason,
    FramePack,
    LookClass,
    LookDemand,
    PlacedLook,
    promoted_class,
)


def walk_key(demand: LookDemand, config: Tier2Config) -> tuple[int, int, int, int, int]:
    """Sort key of rule 4: rank, dated before undated, deadline, older first, look id."""
    rank = promoted_class(demand.cls, demand.age, config.age_promote)
    undated = demand.deadline_frame is None
    return (int(rank), int(undated), demand.deadline_frame or 0, -demand.age, demand.look_id)


def is_starved(demand: LookDemand, config: Tier2Config) -> bool:
    """DEC-027a rule 2: waiting `starve_age` frames and placeable whole (long looks never are)."""
    if demand.age < config.starve_age:
        return False
    return demand.cls is LookClass.SEARCH or demand.dwell_us <= config.non_search_cap_us


def is_protected(frame_k: int, demand: LookDemand) -> bool:
    """DEC-027a rule 3: a CONFIRM look first offered in its own deadline frame (or later)."""
    return (
        demand.cls is LookClass.CONFIRM
        and demand.age == 0
        and demand.deadline_frame is not None
        and demand.deadline_frame <= frame_k
    )


def walk_order(
    frame_k: int, demands: Sequence[LookDemand], config: Tier2Config
) -> list[LookDemand]:
    """DEC-027a rule 4: the `walk_key` order, or protected, starved, rest when one is starved."""
    ordered = sorted(demands, key=lambda d: walk_key(d, config))
    starved = [d for d in ordered if is_starved(d, config)]
    if not starved:
        return ordered
    protected = [d for d in ordered if is_protected(frame_k, d)]
    starved.sort(key=lambda d: (-d.age, walk_key(d, config)))
    front = {d.look_id for d in (*protected, *starved)}
    return [*protected, *starved, *(d for d in ordered if d.look_id not in front)]


def first_offset_us(carry_in_us: int, config: Tier2Config) -> int:
    """Where the first look of a frame may start: 0, or after the carry-in and one guard."""
    return 0 if carry_in_us == 0 else carry_in_us + config.switch_guard_us


def remaining_budget_us(carry_in_us: int, config: Tier2Config) -> int:
    """Time from the first free offset to the frame boundary (T2-04: 66600 after 33300)."""
    return config.frame_us - first_offset_us(carry_in_us, config)


@dataclass(slots=True)
class _Walk:
    """The private mutable state of one `pack_frame` call (never leaves this module)."""

    config: Tier2Config
    search_present: bool
    cap_us: int  # C
    budget_us: int  # K: C with search present, else F
    cursor_us: int  # u: the first free offset
    non_search_us: int  # n: non-search dwell charged to this frame so far
    rx: int = 0
    spill: LookDemand | None = None
    reserve_us: int = 0  # r: the least in-frame part the spill look still needs
    placed: list[PlacedLook] = field(default_factory=list)
    deferred: list[Deferral] = field(default_factory=list)

    @classmethod
    def start(cls, config: Tier2Config, carry_in_us: int, search_present: bool) -> _Walk:
        cap_us = config.non_search_cap_us
        return cls(
            config=config,
            search_present=search_present,
            cap_us=cap_us,
            budget_us=cap_us if search_present else config.frame_us,
            cursor_us=first_offset_us(carry_in_us, config),
            non_search_us=carry_in_us,
        )

    def offer(self, demand: LookDemand) -> DeferReason | None:
        """Place, make the spill look, or return the reason for the deferral."""
        if self.rx + demand.n_rx > self.config.max_rx_per_frame:
            return DeferReason.RX_LIMIT
        if demand.cls is LookClass.SEARCH:
            return self._place(demand)
        if self.spill is not None:
            return DeferReason.NO_ROOM
        if self._spill_eligible(demand):
            return self._take_spill(demand)
        if self.search_present and self.non_search_us + demand.dwell_us > self.cap_us:
            return DeferReason.SEARCH_SHARE
        return self._place(demand)

    def _spill_eligible(self, demand: LookDemand) -> bool:
        if self.search_present:
            return demand.dwell_us > self.cap_us
        return self.cursor_us + demand.dwell_us > self.config.frame_us

    def _take_spill(self, demand: LookDemand) -> DeferReason | None:
        if self.config.max_spill_per_frame == 0:
            return DeferReason.NO_ROOM
        reserve_us = max(demand.dwell_us - self.cap_us, 1)
        if self.budget_us - self.non_search_us < reserve_us:
            return DeferReason.SEARCH_SHARE
        if self.cursor_us > self.config.frame_us - reserve_us:
            return DeferReason.NO_ROOM
        self.spill, self.reserve_us = demand, reserve_us
        self.rx += demand.n_rx
        return None  # its position is fixed after the walk (`finish`)

    def _place(self, demand: LookDemand) -> DeferReason | None:
        frame_us, guard_us = self.config.frame_us, self.config.switch_guard_us
        end_us = self.cursor_us + demand.dwell_us
        if end_us > frame_us - guard_us:
            return DeferReason.NO_ROOM
        if self.spill is not None and end_us + guard_us > frame_us - self.reserve_us:
            return DeferReason.NO_ROOM
        self.placed.append(_placed(demand, self.cursor_us))
        self.cursor_us = end_us + guard_us
        if demand.cls is not LookClass.SEARCH:
            self.non_search_us += demand.dwell_us
        self.rx += demand.n_rx
        return None

    def finish(self) -> int:
        """Fix the spill look after the walk; return `spill_out_us` (0 without one)."""
        if self.spill is None:
            return 0
        frame_us = self.config.frame_us
        start_us = max(self.cursor_us, frame_us - (self.budget_us - self.non_search_us))
        spill_out_us = start_us + self.spill.dwell_us - frame_us
        self._check_invariants(start_us, spill_out_us)
        self.placed.append(_placed(self.spill, start_us))
        return spill_out_us

    def _check_invariants(self, start_us: int, spill_out_us: int) -> None:
        in_frame_us = self.config.frame_us - start_us
        if in_frame_us <= 0:
            raise PackInvariantError(f"spill look starts at {start_us}, outside the frame")
        if spill_out_us > self.cap_us:
            raise PackInvariantError(f"spill_out {spill_out_us} exceeds C = {self.cap_us}")
        if self.non_search_us + in_frame_us > self.budget_us:
            raise PackInvariantError("in-frame non-search dwell exceeds the share")


def _placed(demand: LookDemand, offset_us: int) -> PlacedLook:
    return PlacedLook(
        demand.look_id, demand.task_id, demand.cls, offset_us, demand.dwell_us, demand.n_rx
    )


def _validate(demands: Sequence[LookDemand], carry_in_us: int, config: Tier2Config) -> None:
    cap_us, guard_us, frame_us = config.non_search_cap_us, config.switch_guard_us, config.frame_us
    if not 0 <= carry_in_us <= cap_us:
        raise PackInputInvalid("carry_in_us", f"must be in 0..C = {cap_us}, got {carry_in_us}")
    if len({demand.look_id for demand in demands}) != len(demands):
        raise PackInputInvalid("look_id", "a look id is offered twice in one frame")
    for demand in demands:
        if demand.cls is LookClass.SEARCH:
            if demand.dwell_us > frame_us - guard_us:
                raise PackInputInvalid(f"look {demand.look_id}", "search dwell > F - g")
        elif demand.dwell_us + guard_us > SPILL_LOOKS_PER_CAP_WINDOW * cap_us:
            raise PackInputInvalid(f"look {demand.look_id}", "dwell + g > 2C: never placeable")


def pack_frame(
    frame_k: int, demands: Sequence[LookDemand], carry_in_us: int, config: Tier2Config
) -> FramePack:
    """Fill frame `frame_k` (DEC-026, DEC-027a); the order of `demands` does not matter."""
    _validate(demands, carry_in_us, config)
    search_present = any(demand.cls is LookClass.SEARCH for demand in demands)
    walk = _Walk.start(config, carry_in_us, search_present)
    for demand in walk_order(frame_k, demands, config):
        reason = walk.offer(demand)
        if reason is not None:
            walk.deferred.append(Deferral(demand.look_id, reason))
    spill_out_us = walk.finish()
    return FramePack(frame_k, carry_in_us, tuple(walk.placed), tuple(walk.deferred), spill_out_us)
