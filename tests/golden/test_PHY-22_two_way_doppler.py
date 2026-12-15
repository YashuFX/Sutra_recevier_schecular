"""PHY-22: two-way Doppler, the formula. Golden source: GT_PHYSICS.md (PHY-22).

f 1 GHz, range rate -7000 m/s (closing) gives +46698.97 Hz; +7000 m/s (opening) gives -46698.97 Hz;
tolerance 0.01 Hz; f_D = -2 f rho_dot / c. Mutation: the one-way formula (23349.49) must fail.
The mutation replaces the **product** function `srs.domain.orbit.radar.doppler_two_way_hz`
(P01 PHASE-CHECK N4); the golden assertion looks it up through the module on every call.
"""

from __future__ import annotations

import pytest

from srs.domain.errors import InvariantError
from srs.domain.orbit import radar

pytestmark = pytest.mark.gate("PHY-22")

CARRIER_HZ = 1_000_000_000
RANGE_RATE_MPS = 7000
EXPECTED_HZ = 46698.97
TOLERANCE_HZ = 0.01


def check_two_way_doppler() -> None:
    """The PHY-22 assertions against the product function; AssertionError on a mismatch."""
    closing = radar.doppler_two_way_hz(CARRIER_HZ, -RANGE_RATE_MPS)
    opening = radar.doppler_two_way_hz(CARRIER_HZ, +RANGE_RATE_MPS)
    assert closing == pytest.approx(+EXPECTED_HZ, abs=TOLERANCE_HZ)
    assert opening == pytest.approx(-EXPECTED_HZ, abs=TOLERANCE_HZ)


def test_phy_22_two_way_doppler_closing_is_positive() -> None:
    check_two_way_doppler()


def test_phy_22_mutation_the_one_way_formula_must_fail(monkeypatch: pytest.MonkeyPatch) -> None:
    def one_way(carrier_hz: float, range_rate_mps: float) -> float:
        return -carrier_hz * range_rate_mps / radar.SPEED_OF_LIGHT_MPS

    assert one_way(CARRIER_HZ, -RANGE_RATE_MPS) == pytest.approx(23349.49, abs=TOLERANCE_HZ)
    monkeypatch.setattr(radar, "doppler_two_way_hz", one_way)
    with pytest.raises(AssertionError):
        check_two_way_doppler()


def test_phy_22_mutation_the_wrong_sign_must_fail(monkeypatch: pytest.MonkeyPatch) -> None:
    original = radar.doppler_two_way_hz
    monkeypatch.setattr(radar, "doppler_two_way_hz", lambda f, rate: -original(f, rate))
    with pytest.raises(AssertionError):
        check_two_way_doppler()


def test_phy_22_a_carrier_that_is_not_positive_is_refused() -> None:
    with pytest.raises(InvariantError):
        radar.doppler_two_way_hz(0.0, -RANGE_RATE_MPS)
