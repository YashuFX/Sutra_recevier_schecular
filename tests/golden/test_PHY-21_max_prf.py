"""PHY-21: maximum unambiguous PRF c/2R. Golden source: GT_PHYSICS.md (PHY-21).

Input range 2000000 m; expected 74.9481145 Hz; tolerance 1e-6 Hz (definition).
"""

from __future__ import annotations

import pytest

from srs.domain.errors import InvariantError
from srs.domain.orbit.radar import echo_delay_us, max_prf_hz

pytestmark = pytest.mark.gate("PHY-21")

RANGE_M = 2_000_000
EXPECTED_HZ = 74.9481145
TOLERANCE_HZ = 1e-6
US_PER_S = 1_000_000


def test_phy_21_max_prf_at_2000_km() -> None:
    assert max_prf_hz(RANGE_M) == pytest.approx(EXPECTED_HZ, abs=TOLERANCE_HZ)


def test_phy_21_prf_is_the_inverse_of_the_echo_delay() -> None:
    assert max_prf_hz(RANGE_M) * echo_delay_us(RANGE_M) == pytest.approx(US_PER_S, rel=1e-12)


def test_phy_21_a_range_that_is_not_positive_is_refused() -> None:
    with pytest.raises(InvariantError):
        max_prf_hz(0.0)
