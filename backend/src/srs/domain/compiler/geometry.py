"""The float to integer boundary of the compiler: angles in mdeg, the gate in metres (P05 T1).

New code. Every geometry value P02 gives is a float in SI units; the ICD takes integers, and this
module is the **only** place the conversion happens, each with a stated rounding (P05 "Hardware-
boundary rules"):

- pointing: `round(x * 1000)` to the nearest millidegree (error <= 0.0005 deg against the 0.01 deg
  pointing tolerance); azimuth is clockwise from true north in [0, 360) and a value that rounds
  to 360 000 wraps to 0. ICD-02 carries az 102.266 deg outside the fence's +-60 deg about north,
  so the frame is **absolute** az / el, not boresight relative (Q-board: `PointingFrame`);
- range gate (Physics F-02): `gate_start_m = floor(R_min)` and `gate_end_m = ceil(R_max)`, whole
  metres widened outward on each side. CMP-03 (865 000 +- 20 000 m gives 845 000 - 885 000 m) has
  exact integers, so the rounding never moves it; the mutation tests use a fractional range.
"""

from __future__ import annotations

import math

from srs.domain.compiler.errors import CompileInputInvalid
from srs.domain.orbit.radar import Pointing

MDEG_PER_DEG = 1000
AZ_FULL_TURN_MDEG = 360 * MDEG_PER_DEG


def to_mdeg(angle_deg: float) -> int:
    """Nearest whole millidegree (error <= 0.0005 deg)."""
    return round(angle_deg * MDEG_PER_DEG)


def azimuth_mdeg(azimuth_deg: float) -> int:
    """Azimuth in whole mdeg in [0, 360 000): 359.9996 deg rounds to 360 000 and wraps to 0."""
    return to_mdeg(azimuth_deg) % AZ_FULL_TURN_MDEG


def pointing_mdeg(pointing: Pointing) -> tuple[int, int]:
    """(`tx_az_mdeg`, `tx_el_mdeg`) of a mid-dwell pointing."""
    return azimuth_mdeg(pointing.azimuth_deg), to_mdeg(pointing.elevation_deg)


def range_gate_m(range_m: float, half_length_m: float) -> tuple[int, int]:
    """(`gate_start_m`, `gate_end_m`) about the predicted range, widened outward to whole metres."""
    if not (math.isfinite(range_m) and range_m > 0.0):
        raise CompileInputInvalid(None, "range_m", f"must be a positive number, got {range_m!r}")
    start_m = math.floor(range_m - half_length_m)
    if start_m < 0:
        raise CompileInputInvalid(None, "gate_start_m", f"{start_m} m is below 0: gate too long")
    return start_m, math.ceil(range_m + half_length_m)
