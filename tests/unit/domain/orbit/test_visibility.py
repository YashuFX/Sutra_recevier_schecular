"""Visibility: the fence box (DEC-020), its closed edges, the azimuth wrap, az/el helpers.

Ported from DATS_Samay_Scheduler/backend/tests/unit/domain/test_visibility.py and
tests/golden/test_G-08_cone_synthetic.py (RULES R1.6; G-ids are Samay's, so unit tests). The cone
edge cases become scan-limit edge cases; the site-mask cases (Samay G-09) are not ported: the
fence's own az / el limits replace the mask (decision N1 in the P02 handoff).
"""

from __future__ import annotations

from dataclasses import replace

import numpy as np
import pytest

from srs.domain.orbit.site import Fence
from srs.domain.orbit.visibility import (
    azimuth_elevation_deg,
    in_fence,
    off_boresight_deg,
    relative_azimuth_deg,
)

SUTRA = Fence(0.0, 35.3, -60.0, 60.0, 10.0, 70.0, 0.0, 2000.0, 70.0)
ZENITH_BOX = Fence(0.0, 90.0, -180.0, 180.0, 60.0, 90.0, 0.0, None, 30.0)
RANGE_M = np.array([1.0e6])
M_PER_KM = 1000.0


def direction(az_deg: float, el_deg: float) -> np.ndarray:
    az, el = np.radians(az_deg), np.radians(el_deg)
    return np.array([[np.cos(el) * np.sin(az), np.cos(el) * np.cos(az), np.sin(el)]])


def inside(fence: Fence, az_deg: float, el_deg: float, range_m: float = 1.0e6) -> bool:
    return bool(in_fence(direction(az_deg, el_deg), np.array([range_m]), fence)[0])


def test_azimuth_is_clockwise_from_north() -> None:
    enu = np.vstack([direction(0, 10), direction(90, 10), direction(270, 10)])
    azimuth, elevation = azimuth_elevation_deg(enu)
    assert azimuth == pytest.approx([0.0, 90.0, 270.0])
    assert elevation == pytest.approx([10.0, 10.0, 10.0])


@pytest.mark.parametrize(
    ("azimuth", "boresight", "relative"),
    [
        (10.0, 0.0, 10.0),
        (350.0, 0.0, -10.0),
        (1.0, 359.0, 2.0),
        (359.0, 1.0, -2.0),
        (180.0, 0.0, -180.0),
    ],
)
def test_relative_azimuth_is_wrapped_into_minus_180_180(
    azimuth: float, boresight: float, relative: float
) -> None:
    assert relative_azimuth_deg(np.array([azimuth]), boresight)[0] == pytest.approx(relative)


@pytest.mark.parametrize(
    ("az", "el", "expected"),
    [
        (0.0, 35.3, True),  # on the boresight
        (60.0, 35.3, True),  # az edge, closed
        (60.001, 35.3, False),
        (300.0, 35.3, True),  # -60 about north, the other az edge
        (299.999, 35.3, False),
        (0.0, 10.0, True),  # el_min edge, closed
        (0.0, 9.999, False),
        (0.0, 70.0, True),  # el_max edge, closed
        (0.0, 70.001, False),
        (180.0, 35.3, False),  # behind the array
    ],
)
def test_sutra_fence_edges_are_closed(az: float, el: float, expected: bool) -> None:
    assert inside(SUTRA, az, el) is expected


def test_the_fence_across_north_wraps() -> None:
    """Boresight at 350: azimuths 350 +- 60 span north; 20 is inside, 60 is not."""
    fence = replace(SUTRA, boresight_az_deg=350.0, scan_limit_deg=90.0)
    assert inside(fence, 20.0, 35.3)
    assert inside(fence, 290.0, 35.3)  # -60 edge
    assert not inside(fence, 60.0, 35.3)


def test_the_full_azimuth_range_admits_the_seam_at_180() -> None:
    assert inside(ZENITH_BOX, 180.0, 80.0)
    assert inside(replace(ZENITH_BOX, az_min_deg=-170.0), 180.0, 80.0)  # 180 == +180 <= az_max


def test_range_limits_are_closed_and_an_absent_maximum_is_no_limit() -> None:
    assert inside(SUTRA, 0.0, 35.3, 2000.0 * M_PER_KM)
    assert not inside(SUTRA, 0.0, 35.3, 2000.0 * M_PER_KM + 1.0)
    near = replace(SUTRA, range_min_km=500.0)
    assert inside(near, 0.0, 35.3, 500.0 * M_PER_KM)
    assert not inside(near, 0.0, 35.3, 500.0 * M_PER_KM - 1.0)
    assert inside(replace(SUTRA, range_max_km=None), 0.0, 35.3, 1.0e9)


@pytest.mark.parametrize(("angle_deg", "expected"), [(30.0, True), (30.001, False), (31.0, False)])
def test_scan_limit_edge_about_zenith(angle_deg: float, expected: bool) -> None:
    """Samay G-08: the 30 deg cone edge is closed, 30.001 is out (here el 60 equals scan 30)."""
    wide_el = replace(ZENITH_BOX, el_min_deg=0.0)
    assert inside(wide_el, 90.0, 90.0 - angle_deg) is expected


def test_the_scan_limit_cuts_inside_the_az_el_box() -> None:
    narrow = replace(SUTRA, scan_limit_deg=20.0)
    assert inside(narrow, 0.0, 40.0)  # 4.7 deg off the boresight
    assert not inside(narrow, 55.0, 35.3)  # inside the az limit but 31 deg off the boresight


def test_boresight_tilted_ten_degrees_north() -> None:
    tilted = (0.0, float(np.sin(np.radians(10.0))), float(np.cos(np.radians(10.0))))
    zenith = np.array([[0.0, 0.0, 1.0]])
    assert off_boresight_deg(zenith, tilted)[0] == pytest.approx(10.0, abs=1e-9)


def test_a_vector_of_directions_is_evaluated_row_by_row() -> None:
    enu = np.vstack([direction(0, 35.3), direction(180, 35.3), direction(0, 80)])
    flags = in_fence(enu, np.full(3, 1.0e6), SUTRA)
    assert flags.tolist() == [True, False, False]
