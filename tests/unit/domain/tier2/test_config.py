"""Tier2Config validation and the start-up placeable check (P04 N-C1, DEC-026 rule 7)."""

from __future__ import annotations

import pytest

from srs.domain.tier2.config import Tier2Config, check_placeable
from srs.domain.tier2.errors import Tier2ConfigInvalid

GOOD = {
    "frame_us": 100_000,
    "search_min_share": 0.20,
    "switch_guard_us": 100,
    "age_promote": 3,
    "max_rx_per_frame": 140,
    "max_spill_per_frame": 1,
}


def config(**change: float) -> Tier2Config:
    return Tier2Config(**{**GOOD, **change})  # type: ignore[arg-type]  # keyword dict


def test_the_non_search_cap_is_exact_at_the_defaults_and_for_awkward_shares() -> None:
    assert config().non_search_cap_us == 80_000  # floor(0.8 x 100000), not 79999
    assert config(search_min_share=0.0).non_search_cap_us == 100_000
    assert (
        config(search_min_share=0.3).non_search_cap_us == 70_000
    )  # 0.7 x 1e5 is 70000.00000000001
    assert config(search_min_share=0.35).non_search_cap_us == 65_000
    assert config(search_min_share=0.333).non_search_cap_us == 66_700


@pytest.mark.parametrize(
    "change",
    [
        {"frame_us": 0},
        {"frame_us": 70_000},  # does not divide a minute
        {"search_min_share": -0.1},
        {"search_min_share": 1.0},
        {"search_min_share": float("nan")},
        {"search_min_share": 0.999999},  # C = 0: no room for a look
        {"switch_guard_us": -1},
        {"switch_guard_us": 100_000},
        {"age_promote": 0},
        {"max_rx_per_frame": 0},
        {"max_spill_per_frame": 2},
        {"max_spill_per_frame": -1},
    ],
)
def test_a_bad_value_is_refused_when_the_config_is_built(change: dict[str, float]) -> None:
    with pytest.raises(Tier2ConfigInvalid):
        config(**change)


def test_the_largest_dwell_must_fit_in_two_caps_with_the_guard() -> None:
    check_placeable(config(), 134_760)  # the default table's top class
    check_placeable(config(), 159_900)  # + g 100 = 160 000 = 2C: the limit, kept
    with pytest.raises(Tier2ConfigInvalid, match="2C"):
        check_placeable(config(), 159_901)


def test_spill_off_needs_every_class_dwell_inside_one_frame_below_the_cap() -> None:
    off = config(max_spill_per_frame=0)
    check_placeable(off, 80_000)
    with pytest.raises(Tier2ConfigInvalid, match="forbids spill"):
        check_placeable(off, 80_001)
    check_placeable(config(search_min_share=0.0, max_spill_per_frame=0), 99_900)  # F - g
    with pytest.raises(Tier2ConfigInvalid, match="forbids spill"):
        check_placeable(config(search_min_share=0.0, max_spill_per_frame=0), 99_901)
