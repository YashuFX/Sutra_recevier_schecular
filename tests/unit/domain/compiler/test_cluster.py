"""The 7-beam rx cluster in true-angle space (P05 D1, D7; DEC-029 rules 1-2)."""

from __future__ import annotations

import math

import pytest
from tests.fixtures.sky import true_angle_deg

from srs.domain.compiler.cluster import (
    MAX_CLUSTER_BEAMS,
    beam_direction_deg,
    rx_cluster,
    squint_deg,
    wrap_half_turn_deg,
)
from srs.domain.compiler.errors import CompileInputInvalid, RxOffsetOutOfRange
from srs.domain.icd.messages import RxEntry
from srs.domain.orbit.beam import ALLOWED_BEAMWIDTHS_DEG, BeamConfig

ELEVATIONS_DEG = (10.0, 35.3, 70.0)  # D1: the fence bottom, its boresight and its top
SQUINT_TOLERANCE_DEG = 0.01  # D1: sqrt(3) r +- 0.01 deg in true angle
MDEG = 1000.0


def _beam(bw: float) -> BeamConfig:
    return BeamConfig(bw, bw)


@pytest.mark.parametrize("bw", ALLOWED_BEAMWIDTHS_DEG)
@pytest.mark.parametrize("el", ELEVATIONS_DEG)
@pytest.mark.parametrize("az", [30.0, 200.0, 359.9, 0.1])
def test_every_outer_beam_is_sqrt3_r_from_the_centre_in_true_angle(
    bw: float, el: float, az: float
) -> None:
    """D1 (el 10, 35.3, 70 at bw 1, 3, 5): measured on the **rounded** wire offsets."""
    entries = rx_cluster(az, el, _beam(bw), MAX_CLUSTER_BEAMS)
    assert entries[0] == RxEntry(0, 0)
    for entry in entries[1:]:
        outer_az = az + entry.az_off_mdeg / MDEG
        outer_el = el + entry.el_off_mdeg / MDEG
        angle = true_angle_deg(az, el, outer_az, outer_el)
        assert angle == pytest.approx(math.sqrt(3) * bw / 2, abs=SQUINT_TOLERANCE_DEG)


@pytest.mark.parametrize("bw", ALLOWED_BEAMWIDTHS_DEG)
def test_adjacent_outer_beams_are_one_squint_apart_a_gap_free_hex(bw: float) -> None:
    """Neighbours on the ring are sqrt(3) r apart too: the hex spacing (DEC-029 rule 1)."""
    el = 35.3
    entries = rx_cluster(20.0, el, _beam(bw), MAX_CLUSTER_BEAMS)[1:]
    points = [(20.0 + e.az_off_mdeg / MDEG, el + e.el_off_mdeg / MDEG) for e in entries]
    for index, (az1, el1) in enumerate(points):
        az2, el2 = points[(index + 1) % len(points)]
        assert true_angle_deg(az1, el1, az2, el2) == pytest.approx(
            squint_deg(_beam(bw)), abs=SQUINT_TOLERANCE_DEG
        )


def test_the_raw_az_el_layout_would_collapse_at_the_top_of_the_fence() -> None:
    """The reason for D1: at el 70 a raw 0.866 bw azimuth offset is 0.296 deg of true angle."""
    squint = squint_deg(_beam(1.0))
    assert true_angle_deg(0.0, 70.0, squint, 70.0) == pytest.approx(0.296, abs=1e-3)
    entries = rx_cluster(0.0, 70.0, _beam(1.0), MAX_CLUSTER_BEAMS)
    assert max(abs(e.az_off_mdeg) for e in entries) > 2 * squint * MDEG  # dAz ~ squint / cos 70


@pytest.mark.parametrize("az", [359.9, 0.1, 359.99, 0.0])
def test_az_offsets_near_north_are_small_not_minus_356818(az: float) -> None:
    """D7: unwrapped, az 359.9 deg gives -356 818 mdeg; wrapped, a few thousand mdeg at most."""
    entries = rx_cluster(az, 35.3, _beam(3.0), MAX_CLUSTER_BEAMS)
    bound = squint_deg(_beam(3.0)) / math.cos(math.radians(35.3)) * MDEG * 1.05
    assert all(abs(e.az_off_mdeg) <= bound for e in entries)


def test_the_default_fence_worst_case_is_12483_mdeg() -> None:
    """DEC-029 rule 2: bw 5 deg at el 70 deg, the widest offset the default fence can need."""
    entries = rx_cluster(10.0, 70.0, _beam(5.0), MAX_CLUSTER_BEAMS)
    assert max(abs(e.az_off_mdeg) for e in entries) == 12_483


def test_an_offset_beyond_an_i16_is_a_typed_error_never_a_wrap() -> None:
    with pytest.raises(RxOffsetOutOfRange) as raised:
        rx_cluster(10.0, 83.0, _beam(5.0), MAX_CLUSTER_BEAMS)  # D7: el >= 83 deg at bw 5
    assert raised.value.field == "az_off_mdeg"
    assert abs(raised.value.value_mdeg) >= 32_768


@pytest.mark.parametrize("n_rx", [1, 2, 4, 7])
def test_a_look_takes_the_first_n_entries_centre_first(n_rx: int) -> None:
    full = rx_cluster(25.0, 40.0, _beam(3.0), MAX_CLUSTER_BEAMS)
    assert rx_cluster(25.0, 40.0, _beam(3.0), n_rx) == full[:n_rx]


@pytest.mark.parametrize("n_rx", [0, -1, 8])
def test_n_rx_outside_the_cluster_is_refused(n_rx: int) -> None:
    with pytest.raises(CompileInputInvalid):
        rx_cluster(25.0, 40.0, _beam(3.0), n_rx)


def test_the_entries_are_deterministic_and_distinct() -> None:
    first = rx_cluster(25.0, 40.0, _beam(3.0), MAX_CLUSTER_BEAMS)
    assert first == rx_cluster(25.0, 40.0, _beam(3.0), MAX_CLUSTER_BEAMS)
    assert len(set(first)) == MAX_CLUSTER_BEAMS


@pytest.mark.parametrize(
    ("angle", "expected"),
    [(0.0, 0.0), (180.0, 180.0), (-180.0, 180.0), (190.0, -170.0), (-357.2, 2.8), (540.0, 180.0)],
)
def test_wrap_half_turn_is_the_half_open_interval_minus_180_to_180(
    angle: float, expected: float
) -> None:
    assert wrap_half_turn_deg(angle) == pytest.approx(expected, abs=1e-9)


def test_a_beam_at_squint_zero_is_the_look_direction() -> None:
    az, el = beam_direction_deg(123.0, 45.0, 0.0, 77.0)
    assert (az, el) == pytest.approx((123.0, 45.0), abs=1e-9)
