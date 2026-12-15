"""PHY-03: SGP4 near-Earth drag, T2 at 120 min (GT_PHYSICS.md, unchanged): 1 mm.

Golden source: loop_dev_plan/golden_tests/GT_PHYSICS.md (PHY-03). Ported from
DATS_Samay_Scheduler/tests/golden/test_PHY-03_sgp4_near_earth_drag.py (RULES R1.6).
"""

from __future__ import annotations

import numpy as np
import pytest
from tests.fixtures.orbits import orbit_of

from srs.adapters.orbit.sgp4_teme import propagate_tsince

pytestmark = pytest.mark.gate("PHY-03")

R_KM = (-3935.69800083, 409.10980837, 5471.33577327)
R_TOL_KM = 1e-6  # 1 mm


def test_t2_at_120_minutes() -> None:
    orbit = orbit_of("T2")
    state = propagate_tsince(orbit, 120.0)
    assert np.abs(np.array(state.r_km) - R_KM).max() <= R_TOL_KM
