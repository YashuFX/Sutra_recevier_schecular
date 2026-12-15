"""PHY-20: echo delay 2R/c. Golden source: GT_PHYSICS.md (PHY-20).

Input range 2000000 m; expected 13342.563807926 us; tolerance 1e-6 us (definition). The whole
microsecond form used at the look / ICD boundary is checked as well (P02 N5: rounds up).
"""

from __future__ import annotations

import pytest

from srs.domain.errors import InvariantError
from srs.domain.orbit.radar import echo_delay_us, echo_delay_whole_us

pytestmark = pytest.mark.gate("PHY-20")

RANGE_M = 2_000_000
EXPECTED_US = 13342.563807926
TOLERANCE_US = 1e-6
EXPECTED_WHOLE_US = 13343  # ceil: the receive gate never opens before the echo is back


def test_phy_20_echo_delay_at_2000_km() -> None:
    assert echo_delay_us(RANGE_M) == pytest.approx(EXPECTED_US, abs=TOLERANCE_US)


def test_phy_20_whole_microsecond_form_rounds_up() -> None:
    assert echo_delay_whole_us(RANGE_M) == EXPECTED_WHOLE_US
    assert isinstance(echo_delay_whole_us(RANGE_M), int)


def test_phy_20_a_range_that_is_not_positive_is_refused() -> None:
    for bad in (0.0, -1.0, float("nan")):
        with pytest.raises(InvariantError):
            echo_delay_us(bad)
