"""PHY-02: SGP4 deep-space case, T1 at 360 min (GT_PHYSICS.md, unchanged): 1 mm.

Golden source: loop_dev_plan/golden_tests/GT_PHYSICS.md (PHY-02). Ported from
DATS_Samay_Scheduler/tests/golden/test_PHY-02_sgp4_deep_space.py (RULES R1.6).
"""

from __future__ import annotations

import numpy as np
import pytest
from tests.fixtures.orbits import orbit_of

from srs.adapters.orbit.sgp4_teme import propagate_tsince

pytestmark = pytest.mark.gate("PHY-02")

R_KM = (-7154.03120202, -3783.17682504, -3536.19412294)
R_TOL_KM = 1e-6  # 1 mm


def test_t1_at_360_minutes() -> None:
    orbit = orbit_of("T1")
    state = propagate_tsince(orbit, 360.0)
    assert np.abs(np.array(state.r_km) - R_KM).max() <= R_TOL_KM
