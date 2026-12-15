"""The SGP4 TEME adapter: Vallado states, the error codes, the sgp4 message map (P02 T1).

Ported from DATS_Samay_Scheduler/tests/golden/test_G-01_sgp4_vallado_00005.py, test_G-02_*.py and
test_G-03_sgp4_error_code.py (RULES R1.6); the G-ids are Samay's, so these are unit tests. The
propagator-level half of G-03 comes with the Skyfield propagator (S2). The gate versions of the
same numbers are PHY-01..04 in tests/golden.
"""

from __future__ import annotations

import numpy as np
import pytest
from sgp4.api import SGP4_ERRORS
from tests.fixtures.orbits import orbit_of, vallado_cases

from srs.adapters.orbit.sgp4_teme import (
    UNKNOWN_ERROR_CODE,
    code_of_message,
    propagate_lines,
    propagate_tsince,
    satrec_of,
)
from srs.domain.orbit.errors import OrbitError

R_TOL_KM = 1e-6
V_TOL_KMPS = 1e-8  # tighter than the golden 1 mm/s; the Samay G-01 / G-02 tolerance
# (fixture, tsince min, r km, v km/s or None where only r is listed)
CASES = (
    (
        "T1",
        0.0,
        (7022.46529266, -1400.08296755, 0.03995155),
        (1.893841015, 6.405893759, 4.534807250),
    ),
    (
        "T1",
        360.0,
        (-7154.03120202, -3783.17682504, -3536.19412294),
        (4.741887409, -4.151817765, -2.093935425),
    ),
    (
        "T2",
        120.0,
        (-3935.69800083, 409.10980837, 5471.33577327),
        (-3.374784183, -6.635211043, -1.942056221),
    ),
    ("T3", 0.0, (-2715.28237486, -6619.26436889, -0.01341443), None),
    (
        "T3",
        120.0,
        (-1816.87920942, -1835.78762132, 6661.07926465),
        (2.325140071, 6.655669329, 2.463394512),
    ),
)


@pytest.mark.parametrize(("name", "tsince_min", "r_km", "v_kmps"), CASES)
def test_state_matches_vallado(
    name: str, tsince_min: float, r_km: tuple[float, ...], v_kmps: tuple[float, ...] | None
) -> None:
    state = propagate_tsince(orbit_of(name), tsince_min)
    assert np.linalg.norm(np.array(state.r_km) - r_km) <= R_TOL_KM
    if v_kmps is not None:
        assert np.linalg.norm(np.array(state.v_kmps) - v_kmps) <= V_TOL_KMPS


def case_33333() -> tuple[str, str]:
    case = next(c for c in vallado_cases() if c.norad == "33333")
    return case.line1, case.line2


@pytest.mark.parametrize("tsince_min", [0.0, 5.0, 10.0, 15.0, 20.0])
def test_33333_propagates_on_the_5_minute_grid_to_20_minutes(tsince_min: float) -> None:
    assert np.isfinite(propagate_lines(*case_33333(), tsince_min).r_km).all()


def test_error_4_at_25_minutes_raises_orbit_error_with_the_code_and_the_satellite() -> None:
    with pytest.raises(OrbitError) as raised:
        propagate_lines(*case_33333(), 25.0)
    assert raised.value.code == 4
    assert raised.value.norad_id == 33333
    assert "SGP4 error 4" in str(raised.value)


def test_satrec_of_is_the_wgs72_record_of_the_lines() -> None:
    satrec = satrec_of(orbit_of("T1"))
    assert satrec.satnum == 5
    code, r, _ = satrec.sgp4_tsince(0.0)
    assert code == 0
    assert r[0] == pytest.approx(7022.46529266, abs=R_TOL_KM)


def test_code_of_message_maps_every_sgp4_message_and_unknown_ones() -> None:
    for code, message in SGP4_ERRORS.items():
        assert code_of_message(message) == code
    assert code_of_message("not an sgp4 message") == UNKNOWN_ERROR_CODE
    assert code_of_message(None) == UNKNOWN_ERROR_CODE
