"""Mutation tests of the compiler (P05 D12, PC-P4): each wrong version of a rule must fail.

Each `check_*` asserts the rule through `compile_frame` (the product path, not a helper). The real
code passes it; a mutant that replaces the one product function behind the rule makes it raise
`AssertionError` (or the typed error the mutant provokes), which `pytest.raises` below demands.
Same pattern as GT PHY-25's mutation tests (P02 N4).

(a) start-of-dwell pointing, (b) az / el swapped, (c) a raw az / el cluster, (d) an unwrapped
delta-az, (e) truncation instead of nearest, no 360 000 to 0 wrap, gate floor / ceil swapped.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import replace

import pytest
from tests.fixtures.compiling import FRAME_K, T_FRAME_US, default_config, one_look, sky_at
from tests.fixtures.sky import true_angle_deg

from srs.domain.compiler import cluster, geometry
from srs.domain.compiler.cluster import squint_deg
from srs.domain.compiler.compile import compile_frame
from srs.domain.compiler.config import CompilerConfig
from srs.domain.compiler.errors import RxOffsetOutOfRange
from srs.domain.icd.errors import IcdFieldOutOfRange
from srs.domain.icd.messages import PlanLook
from srs.domain.orbit import radar as radar_geometry
from srs.domain.orbit.beam import BeamConfig
from srs.domain.orbit.elements import OrbitElementSet
from srs.domain.orbit.ports import Propagator
from srs.domain.orbit.radar import Pointing
from srs.domain.orbit.site import Fence, RadarSite, Site

POINTING_TOL_MDEG = 10  # the 0.01 deg pointing tolerance (PHY-25)
SQUINT_TOL_DEG = 0.01
MDEG = 1000.0
# A mutant is caught by the rule's assertion, or earlier by a typed error the wrong value provokes
CAUGHT = (AssertionError, RxOffsetOutOfRange, IcdFieldOutOfRange)


def wide_config() -> CompilerConfig:
    """A fence open to every direction above 10 deg, so ICD-02's az / el can be compiled."""
    base = default_config()
    fence = Fence(0.0, 90.0, -180.0, 180.0, 10.0, 90.0, 0.0, None, 180.0)
    return replace(base, radar_site=RadarSite(base.radar_site.site, fence))


def compile_look(sky_kw: dict[str, float], cfg: CompilerConfig, n_rx: int = 1) -> PlanLook:
    pack, specs = one_look(cfg, sky_at(**sky_kw), n_rx=n_rx)
    return compile_frame(1, FRAME_K, T_FRAME_US, pack, specs, cfg).body.looks[0]


# --- the rules, as assertions on the compiled look --------------------------------------------


def check_pointing_is_mid_dwell() -> None:
    wire = compile_look({"az_rate_dps": 1.0}, default_config())
    expected_az_mdeg = (30.0 + 1.0 * (wire.dwell_us // 2) / 1e6) * MDEG
    assert abs(wire.tx_az_mdeg - expected_az_mdeg) <= POINTING_TOL_MDEG  # start is 33 mdeg off


def check_az_is_first_and_el_second() -> None:
    wire = compile_look({"az_deg": 102.266, "el_deg": 82.357}, wide_config())  # ICD-02's angles
    assert (wire.tx_az_mdeg, wire.tx_el_mdeg) == (102_266, 82_357)


def check_cluster_is_true_angle() -> None:
    cfg = replace(default_config(), beam=BeamConfig(1.0, 1.0))
    az, el = 10.0, 70.0
    wire = compile_look({"az_deg": az, "el_deg": el}, cfg, n_rx=7)
    assert len(wire.rx) == 7
    for entry in wire.rx[1:]:
        angle = true_angle_deg(az, el, az + entry.az_off_mdeg / MDEG, el + entry.el_off_mdeg / MDEG)
        assert angle == pytest.approx(0.866, abs=SQUINT_TOL_DEG)  # a raw layout gives 0.296 at some


def check_delta_az_is_wrapped() -> None:
    wire = compile_look({"az_deg": 359.9, "el_deg": 35.3}, default_config(), n_rx=7)
    bound = squint_deg(BeamConfig(3.0, 3.0)) / math.cos(math.radians(35.3)) * MDEG * 1.05
    assert all(abs(entry.az_off_mdeg) <= bound for entry in wire.rx)


def check_angles_round_to_nearest() -> None:
    wire = compile_look({"az_deg": 30.0006, "el_deg": 45.0006}, default_config())
    assert (wire.tx_az_mdeg, wire.tx_el_mdeg) == (30_001, 45_001)  # truncation gives 30000 / 45000


def check_azimuth_360000_wraps_to_zero() -> None:
    assert compile_look({"az_deg": 359.9996}, default_config()).tx_az_mdeg == 0


def check_gate_widens_outward() -> None:
    wire = compile_look({"range_m": 865_000.4}, default_config())
    assert (wire.gate_start_m, wire.gate_end_m) == (845_000, 885_001)  # floor start, ceil end


CHECKS: list[Callable[[], None]] = [
    check_pointing_is_mid_dwell,
    check_az_is_first_and_el_second,
    check_cluster_is_true_angle,
    check_delta_az_is_wrapped,
    check_angles_round_to_nearest,
    check_azimuth_360000_wraps_to_zero,
    check_gate_widens_outward,
]


@pytest.mark.parametrize("check", CHECKS, ids=lambda fn: fn.__name__)
def test_the_real_compiler_satisfies_every_rule(check: Callable[[], None]) -> None:
    check()


# --- the mutants --------------------------------------------------------------------------------


def _start_of_dwell(
    propagator: Propagator, orbit: OrbitElementSet, site: Site, t_start_us: int, dwell_us: int
) -> Pointing:
    return radar_geometry.pointing_at_time(propagator, orbit, site, t_start_us)


def test_mutant_a_pointing_at_the_start_of_the_dwell_is_caught(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(radar_geometry, "pointing_at", _start_of_dwell)
    with pytest.raises(AssertionError):
        check_pointing_is_mid_dwell()


def test_mutant_a2_a_mid_dwell_function_that_returns_the_start_is_caught(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(radar_geometry, "mid_dwell_us", lambda t_start_us, dwell_us: t_start_us)
    with pytest.raises(AssertionError):
        check_pointing_is_mid_dwell()


def test_mutant_b_az_and_el_swapped_is_caught(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        geometry,
        "pointing_mdeg",
        lambda p: (geometry.to_mdeg(p.elevation_deg), geometry.azimuth_mdeg(p.azimuth_deg)),
    )
    with pytest.raises(CAUGHT):
        check_az_is_first_and_el_second()


def _raw_offset(
    azimuth_deg: float, elevation_deg: float, squint: float, bearing_deg: float
) -> tuple[float, float]:
    bearing = math.radians(bearing_deg)
    return squint * math.cos(bearing), squint * math.sin(bearing)  # az / el offsets, not (u, v)


def test_mutant_c_a_raw_az_el_cluster_is_caught(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(cluster, "offset_deg", _raw_offset)
    with pytest.raises(AssertionError):
        check_cluster_is_true_angle()


def test_mutant_d_an_unwrapped_delta_az_is_caught(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(cluster, "wrap_half_turn_deg", lambda angle_deg: angle_deg)
    with pytest.raises(CAUGHT):
        check_delta_az_is_wrapped()


def test_mutant_e1_truncation_instead_of_nearest_is_caught(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(geometry, "to_mdeg", lambda angle_deg: int(angle_deg * 1000))
    with pytest.raises(AssertionError):
        check_angles_round_to_nearest()


def test_mutant_e2_no_360000_to_0_wrap_is_caught(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(geometry, "azimuth_mdeg", geometry.to_mdeg)
    with pytest.raises(CAUGHT):
        check_azimuth_360000_wraps_to_zero()


def test_mutant_e3_gate_floor_and_ceil_swapped_is_caught(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        geometry,
        "range_gate_m",
        lambda range_m, half_m: (math.ceil(range_m - half_m), math.floor(range_m + half_m)),
    )
    with pytest.raises(AssertionError):
        check_gate_widens_outward()
