"""Tier 2 configuration: the frame length, the search share, the guard, aging and the limits.

Same pattern as `tier1.config.Tier1Config` (P03 S1): the domain holds no default (RULES R3.5);
every value arrives from `Settings.tier2_config()`, which names the source of each default.
Validation happens when the object is built (N-C1), so `pack_frame` never re-checks a limit.

The non-search cap per frame is `C = floor((1 - s) F)`, computed **exactly** from the decimal
text of `s` (0.20 gives 80000, never 79999 from a float product; DEC-026). `check_placeable` is
the start-up check of DEC-026 rule 7: the largest waveform-class dwell plus the guard must fit in
two caps, or a look of that class could never be placed.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from fractions import Fraction

from srs.domain.tier2.errors import Tier2ConfigInvalid
from srs.domain.time.grid import frame_us_is_valid

SPILL_OPTIONS = (0, 1)  # DEC-026: the board executes one boundary-crossing look per frame, or none
STARVE_PROMOTION_STEPS = 2  # DEC-027a: starved at 2 x age_promote (search -> cued -> track)
SPILL_LOOKS_PER_CAP_WINDOW = 2  # a spill look is placed over two frames: dwell + g <= 2 C


@dataclass(frozen=True, slots=True)
class Tier2Config:
    """Everything `pack_frame` reads; frozen and validated at construction."""

    frame_us: int
    search_min_share: float
    switch_guard_us: int
    age_promote: int
    max_rx_per_frame: int
    max_spill_per_frame: int

    def __post_init__(self) -> None:
        if not frame_us_is_valid(self.frame_us):
            raise Tier2ConfigInvalid("frame_us", "must be positive and divide a minute")
        share = self.search_min_share
        if not (math.isfinite(share) and 0.0 <= share < 1.0):
            raise Tier2ConfigInvalid("search_min_share", f"must be in [0, 1), got {share!r}")
        if self.switch_guard_us < 0:
            raise Tier2ConfigInvalid("switch_guard_us", "must be >= 0")
        if self.age_promote < 1:
            raise Tier2ConfigInvalid("age_promote", "must be >= 1")
        if self.max_rx_per_frame < 1:
            raise Tier2ConfigInvalid("max_rx_per_frame", "must be >= 1")
        if self.max_spill_per_frame not in SPILL_OPTIONS:
            raise Tier2ConfigInvalid("max_spill_per_frame", f"must be one of {SPILL_OPTIONS}")
        if self.non_search_cap_us < 1 or self.switch_guard_us >= self.frame_us:
            raise Tier2ConfigInvalid("search_min_share", "leaves no room in a frame")

    @property
    def non_search_cap_us(self) -> int:
        """C = floor((1 - s) F), exact: the most non-search dwell a frame may carry with search."""
        keep = 1 - Fraction(repr(self.search_min_share))
        return math.floor(keep * self.frame_us)

    @property
    def starve_age(self) -> int:
        """The age of a starved demand: 2 x `age_promote` (DEC-027a rule 1), derived, not a key.

        It is the age at which a search look has climbed the whole ladder (search, cued at
        `age_promote`, track at 2 x `age_promote`) and is still waiting.
        """
        return STARVE_PROMOTION_STEPS * self.age_promote


def check_placeable(config: Tier2Config, largest_dwell_us: int) -> None:
    """Start-up check (DEC-026 rule 7): the largest class dwell + g must be placeable.

    A non-search look needs dwell + g <= 2 C (it can spill over one frame boundary and no more),
    and with `max_spill_per_frame` 0 it must end inside one frame: dwell <= min(C, F - g).
    """
    cap_us, guard_us = config.non_search_cap_us, config.switch_guard_us
    if largest_dwell_us + guard_us > SPILL_LOOKS_PER_CAP_WINDOW * cap_us:
        raise Tier2ConfigInvalid(
            "waveform table",
            f"the largest dwell {largest_dwell_us} us + guard exceeds 2C = {2 * cap_us} us",
        )
    in_frame_us = min(cap_us, config.frame_us - guard_us)
    if config.max_spill_per_frame == 0 and largest_dwell_us > in_frame_us:
        raise Tier2ConfigInvalid(
            "max_spill_per_frame",
            f"0 forbids spill, but dwell {largest_dwell_us} us is over {in_frame_us} us",
        )
