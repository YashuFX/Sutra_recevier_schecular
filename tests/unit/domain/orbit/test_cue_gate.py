"""GATE_TOO_SHORT: k sigma + |rho_dot| D / 2 > h (P05 D4 / D15, DEC-029 rule 3, PC-P3)."""

from __future__ import annotations

import pytest

from srs.domain.orbit.beam import BeamConfig, coverage_radius_deg
from srs.domain.orbit.cue import (
    CueModel,
    DegradedReason,
    GateWindow,
    evaluate_cue,
    range_walk_m,
)

KM = 1000.0
H_M = 20_000.0
K = 3.0
RHO_DOT = 7_000.0  # LEO closing speed bound, m/s
DWELL_US = 134_760  # 10 pulses of the 2020 km class (DEC-023a)
GATE = GateWindow(H_M, RHO_DOT, DWELL_US)
FLAT = GateWindow(H_M, 0.0, DWELL_US)
EPOCH_US = 1_000_000_000_000


def _evaluate(
    sigma_m: float, range_m: float, bw_deg: float = 3.0, gate: GateWindow | None = GATE
) -> tuple[DegradedReason, ...]:
    model = CueModel(K, sigma_m, 0.0)
    radius = coverage_radius_deg(BeamConfig(bw_deg, bw_deg))
    return evaluate_cue(model, EPOCH_US, EPOCH_US, range_m, radius, gate).reasons


def test_the_range_walk_is_471_7_m_at_7_km_per_s_over_the_top_class_dwell() -> None:
    assert range_walk_m(RHO_DOT, DWELL_US) == pytest.approx(471.66)
    assert range_walk_m(-RHO_DOT, DWELL_US) == range_walk_m(RHO_DOT, DWELL_US)  # sign is dropped
    assert range_walk_m(0.0, DWELL_US) == 0.0


def test_the_sigma_limit_moves_from_6667_to_6509_m() -> None:
    assert (H_M - range_walk_m(0.0, DWELL_US)) / K == pytest.approx(6_666.67, abs=0.01)
    assert (H_M - range_walk_m(RHO_DOT, DWELL_US)) / K == pytest.approx(6_509.44, abs=0.01)


def test_sigma_6500_is_ok_and_6520_is_gate_too_short_at_7_km_per_s() -> None:
    assert _evaluate(6_500.0, 1_500 * KM) == ()
    assert _evaluate(6_520.0, 1_500 * KM) == (DegradedReason.GATE_TOO_SHORT,)


def test_without_the_walk_6520_still_fits_so_the_walk_term_decides() -> None:
    assert _evaluate(6_520.0, 1_500 * KM, gate=FLAT) == ()  # 19 560 <= 20 000
    assert _evaluate(6_667.0, 1_500 * KM, gate=FLAT) == (DegradedReason.GATE_TOO_SHORT,)


def test_the_rule_is_strict_at_the_limit() -> None:
    exactly = CueModel(1.0, H_M, 0.0)
    ok = evaluate_cue(exactly, EPOCH_US, EPOCH_US, 1_500 * KM, 9.0, GateWindow(H_M, 0.0, 0))
    assert ok.reasons == ()
    over = evaluate_cue(exactly, EPOCH_US, EPOCH_US, 1_500 * KM, 9.0, GateWindow(H_M - 0.1, 0.0, 0))
    assert over.reasons == (DegradedReason.GATE_TOO_SHORT,)


def test_a_p04_call_without_a_gate_is_unchanged() -> None:
    assert _evaluate(8_000.0, 1_500 * KM, gate=None) == ()  # 0.9 deg box, no range test asked
    wide = _evaluate(50_000.0, 100 * KM, gate=None)
    assert wide == (DegradedReason.BOX_TOO_WIDE,)


@pytest.mark.parametrize("bw_deg", [3.0, 5.0])
def test_at_3_and_5_deg_a_cue_that_passes_the_angle_test_fails_the_range_test(
    bw_deg: float,
) -> None:
    """D4: at 1 500 km sigma 8 km is a 0.9 deg box (inside 1.5 and 2.5 deg) but 24 km > 20 km."""
    assert _evaluate(8_000.0, 1_500 * KM, bw_deg) == (DegradedReason.GATE_TOO_SHORT,)


def test_below_the_crossover_range_the_angle_test_binds_first_at_3_deg() -> None:
    """Range binds beyond ~764 km at 3 deg: at 700 km the same cue is BOX_TOO_WIDE as well."""
    both = _evaluate(8_000.0, 700 * KM, 3.0)
    assert both == (DegradedReason.BOX_TOO_WIDE, DegradedReason.GATE_TOO_SHORT)


@pytest.mark.parametrize("range_km", [300, 764, 1_000, 1_500, 2_000])
def test_at_1_deg_the_range_test_never_binds_alone_inside_2000_km(range_km: int) -> None:
    """Crossover 2 292 km at 1 deg: whenever GATE_TOO_SHORT fires the angle test fires too."""
    for sigma_m in range(0, 30_001, 250):
        reasons = _evaluate(float(sigma_m), range_km * KM, 1.0)
        if DegradedReason.GATE_TOO_SHORT in reasons:
            assert DegradedReason.BOX_TOO_WIDE in reasons


def test_the_stale_tle_reason_stays_before_gate_too_short() -> None:
    model = CueModel(K, 6_520.0, 0.0, stale_age_us=1)
    ev = evaluate_cue(model, EPOCH_US, EPOCH_US + 5, 1_500 * KM, 9.0, GATE)
    assert ev.reasons == (DegradedReason.STALE_TLE, DegradedReason.GATE_TOO_SHORT)
    assert ev.explanation == "STALE_TLE, GATE_TOO_SHORT"
