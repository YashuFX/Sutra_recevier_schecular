"""PHY-01: SGP4 TEME, T1 at tsince 0 (GT_PHYSICS.md, unchanged): 1 mm and 1 mm/s.

Golden source: loop_dev_plan/golden_tests/GT_PHYSICS.md (PHY-01). Ported from
DATS_Samay_Scheduler/tests/golden/test_PHY-01_sgp4_teme_t0.py (RULES R1.6).
"""

from __future__ import annotations

import numpy as np
import pytest
from tests.fixtures.orbits import orbit_of

from srs.adapters.orbit.sgp4_teme import propagate_tsince

pytestmark = pytest.mark.gate("PHY-01")

R_KM = (7022.46529266, -1400.08296755, 0.03995155)
V_KMPS = (1.893841015, 6.405893759, 4.534807250)
R_TOL_KM = 1e-6  # 1 mm
V_TOL_KMPS = 1e-6  # 1 mm/s


def test_t1_at_epoch() -> None:
    orbit = orbit_of("T1")
    state = propagate_tsince(orbit, 0.0)
    assert np.abs(np.array(state.r_km) - R_KM).max() <= R_TOL_KM
    assert np.abs(np.array(state.v_kmps) - V_KMPS).max() <= V_TOL_KMPS
