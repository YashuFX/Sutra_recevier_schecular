"""PHY-04 (and the full-set part of G-02): every SGP4-VER state within 1 mm, same error codes.

Golden source: loop_dev_plan/golden_tests/GT_PHYSICS.md (PHY-04). Ported from
DATS_Samay_Scheduler/tests/golden/test_PHY-04_sgp4_vallado_full_set.py (RULES R1.6).


Reference states are the AIAA 2006-6753 `tcppver.out`. That file prints no error codes: where
Vallado's program failed it repeats the previous state ("use previous data line", case 33334
at t = 0) or stops (33333 after 20 min). Those are asserted as OrbitError with the code that
sgp4 documents for them (Samay FND-004: the sgp4 error codes are never swallowed).
"""

from __future__ import annotations

import numpy as np
import pytest
from tests.fixtures.orbits import ValladoCase, vallado_cases

from srs.adapters.orbit.sgp4_teme import propagate_lines
from srs.domain.orbit.errors import OrbitError

pytestmark = pytest.mark.gate("PHY-04")

R_TOL_KM = 1e-6  # 1 mm
V_TOL_KMPS = 1e-6  # 1 mm/s
# (norad, tsince min) -> sgp4 error code; the reference output has no valid state there.
EXPECTED_ERRORS = {("33334", 0.0): 3, ("33333", 25.0): 4}

CASES = vallado_cases()


def test_the_whole_set_is_present() -> None:
    assert len(CASES) == 33
    assert sum(len(c.states) for c in CASES) == 667


@pytest.mark.parametrize("case", CASES, ids=[f"{c.norad}-{i}" for i, c in enumerate(CASES)])
def test_every_reference_state_matches(case: ValladoCase) -> None:
    for tsince_min, r_km, v_kmps in case.states:
        expected_code = EXPECTED_ERRORS.get((case.norad, tsince_min))
        if expected_code is not None:
            with pytest.raises(OrbitError) as raised:
                propagate_lines(case.line1, case.line2, tsince_min)
            assert raised.value.code == expected_code
            continue
        state = propagate_lines(case.line1, case.line2, tsince_min)
        assert np.linalg.norm(np.array(state.r_km) - r_km) <= R_TOL_KM
        assert np.linalg.norm(np.array(state.v_kmps) - v_kmps) <= V_TOL_KMPS


def test_33333_fails_with_error_4_after_the_last_reference_row() -> None:
    case = next(c for c in CASES if c.norad == "33333")
    assert case.states[-1][0] == 20.0
    with pytest.raises(OrbitError) as raised:
        propagate_lines(case.line1, case.line2, 25.0)
    assert raised.value.code == EXPECTED_ERRORS[("33333", 25.0)]
