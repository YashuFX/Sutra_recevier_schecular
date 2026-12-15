"""The common fixture of GT_CORE.md, copied exactly (RULES R5.2): never edit a value here.

Source: loop_dev_plan/golden_tests/GT_CORE.md, "Common fixture". Times are int64 us UTC.
"""

from __future__ import annotations

from typing import NamedTuple

T0_US = 1_793_873_100_000_000  # 2026-11-05T10:05:00Z
FRAME_US = 100_000
LEAD_FRAMES = 2
ARM_LEAD_US = 500_000


class FixtureRow(NamedTuple):
    """One row of the common fixture table."""

    label: str  # clock time (UTC)
    t_us: int
    frame_k: int
    met_us: int


FIXTURE_ROWS = (
    FixtureRow("10:04:00.800", 1_793_873_040_800_000, -592, -59_200_000),
    FixtureRow("10:04:59.700", 1_793_873_099_700_000, -3, -300_000),
    FixtureRow("10:04:59.800", 1_793_873_099_800_000, -2, -200_000),
    FixtureRow("10:06:00.050", 1_793_873_160_050_000, 600, 60_050_000),
    FixtureRow("10:06:30.020", 1_793_873_190_020_000, 900, 90_020_000),
    FixtureRow("10:06:30.300", 1_793_873_190_300_000, 903, 90_300_000),
    FixtureRow("10:06:59.950", 1_793_873_219_950_000, 1199, 119_950_000),
    FixtureRow("10:07:00.000", 1_793_873_220_000_000, 1200, 120_000_000),
)

# Clock times used by C-02 (the same rows as above, by name).
T_1004_00_800 = 1_793_873_040_800_000
T_1004_59_700 = 1_793_873_099_700_000
