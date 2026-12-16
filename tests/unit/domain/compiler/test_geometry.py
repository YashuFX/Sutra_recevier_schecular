"""The float to integer boundary: mdeg rounding, the 360000 wrap and the metre gate (P05 T1)."""

from __future__ import annotations

import pytest

from srs.domain.compiler.errors import CompileInputInvalid
from srs.domain.compiler.geometry import (
    azimuth_mdeg,
    pointing_mdeg,
    range_gate_m,
    to_mdeg,
)
from srs.domain.orbit.radar import Pointing


@pytest.mark.parametrize(
    ("angle_deg", "expected"),
    [(102.266, 102_266), (102.2664, 102_266), (102.2666, 102_267), (-0.0004, 0), (-0.0006, -1)],
)
def test_angles_round_to_the_nearest_millidegree_not_truncate(
    angle_deg: float, expected: int
) -> None:
    assert to_mdeg(angle_deg) == expected


@pytest.mark.parametrize(
    ("azimuth_deg", "expected"),
    [(0.0, 0), (102.266, 102_266), (359.999, 359_999), (359.9996, 0), (359.9994, 359_999)],
)
def test_an_azimuth_that_rounds_to_360000_wraps_to_zero(azimuth_deg: float, expected: int) -> None:
    assert azimuth_mdeg(azimuth_deg) == expected


def test_pointing_is_azimuth_then_elevation() -> None:
    point = Pointing(0, azimuth_deg=102.266, elevation_deg=82.357, range_m=1.0, range_rate_mps=0.0)
    assert pointing_mdeg(point) == (102_266, 82_357)  # ICD-02's az / el order


def test_cmp_03_values_are_exact_integers() -> None:
    assert range_gate_m(865_000.0, 20_000.0) == (845_000, 885_000)


@pytest.mark.parametrize(
    ("range_m", "expected"),
    [
        (865_000.4, (845_000, 885_001)),
        (864_999.6, (844_999, 885_000)),
        (865_000.0001, (845_000, 885_001)),
    ],
)
def test_the_gate_widens_outward_floor_start_ceil_end(
    range_m: float, expected: tuple[int, int]
) -> None:
    assert range_gate_m(range_m, 20_000.0) == expected


def test_a_gate_that_would_start_below_zero_is_a_typed_error() -> None:
    with pytest.raises(CompileInputInvalid) as raised:
        range_gate_m(10_000.0, 20_000.0)
    assert raised.value.field == "gate_start_m"


@pytest.mark.parametrize("bad", [0.0, -5.0, float("nan"), float("inf")])
def test_a_non_positive_or_non_finite_range_is_refused(bad: float) -> None:
    with pytest.raises(CompileInputInvalid):
        range_gate_m(bad, 20_000.0)
