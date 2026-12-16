"""The 7-beam receive cluster as ICD rx offsets, in true-angle (direction-cosine) space (P05 D1/D7).

New code. A look carries `n_rx` receive beams: the centre beam (offset 0, 0) and up to six outer
beams. The outer beams sit at true angle `squint = sqrt(3) r = CLUSTER_SQUINT_BEAMWIDTHS * bw`
(r = bw / 2) from the look direction, at bearings 0, 60, ..., 300 degrees about it (DEC-029
rule 1). They are laid out in the tangent plane of the **look direction**, never as raw
azimuth / elevation offsets: at elevation 70 deg an azimuth offset is a true angle of only
`dAz cos 70 = 0.34 dAz`, so a raw cluster collapses at the top of the fence (Physics P3-N10).

For each beam the direction is `d cos s + sin s (cos b e_az + sin b e_el)` with `e_az` the unit
vector of increasing azimuth and `e_el` that of increasing elevation at the look; it is converted
back to (az, el) and the ICD offsets are `dAz` wrapped to (-180, 180] deg (so a look within one
squint of north does not give -356 818 mdeg) and `dEl`, each `round(x * 1000)`. `az_off_mdeg` is
dAz, not dAz cos el (Q-board, ADR 0005). An offset outside an i16 (el >= 83 deg at 5 deg
beamwidth) is `RxOffsetOutOfRange`, never a silent wrap.

ASSUMPTION (Q-board): the board's cluster layout is a centre beam plus a hexagonal ring; the
order of the entries (centre first, then bearing 0 = increasing azimuth, going counter-clockwise
in (e_az, e_el)) is ours. A different board layout is an ADR 0005 amendment.
"""

from __future__ import annotations

import math

from srs.domain.compiler import geometry
from srs.domain.compiler.errors import CompileInputInvalid, RxOffsetOutOfRange
from srs.domain.icd.messages import RxEntry
from srs.domain.orbit.beam import CLUSTER_SQUINT_BEAMWIDTHS, BeamConfig

OUTER_BEAMS = 6  # hexagonal ring around the centre beam
MAX_CLUSTER_BEAMS = 1 + OUTER_BEAMS
BEARING_STEP_DEG = 360.0 / OUTER_BEAMS
HALF_TURN_DEG = 180.0
FULL_TURN_DEG = 360.0
I16_LIMIT_MDEG = 1 << 15  # offsets must lie in [-32768, 32767]


def wrap_half_turn_deg(angle_deg: float) -> float:
    """`angle_deg` wrapped into (-180, 180]."""
    wrapped = (angle_deg + HALF_TURN_DEG) % FULL_TURN_DEG - HALF_TURN_DEG
    return HALF_TURN_DEG if wrapped == -HALF_TURN_DEG else wrapped


def squint_deg(beam: BeamConfig) -> float:
    """Centre to outer beam, true angle: sqrt(3) r = 0.866 bw, derived from the beamwidth."""
    return CLUSTER_SQUINT_BEAMWIDTHS * beam.beamwidth_deg


def beam_direction_deg(
    azimuth_deg: float, elevation_deg: float, squint: float, bearing_deg: float
) -> tuple[float, float]:
    """(az, el) of the beam at true angle `squint` and `bearing` from the look direction."""
    az, el = math.radians(azimuth_deg), math.radians(elevation_deg)
    s, b = math.radians(squint), math.radians(bearing_deg)
    centre = (math.cos(el) * math.sin(az), math.cos(el) * math.cos(az), math.sin(el))
    toward_az = (math.cos(az), -math.sin(az), 0.0)
    toward_el = (-math.sin(el) * math.sin(az), -math.sin(el) * math.cos(az), math.cos(el))
    east, north, up = (
        math.cos(s) * c + math.sin(s) * (math.cos(b) * a + math.sin(b) * e)
        for c, a, e in zip(centre, toward_az, toward_el, strict=True)
    )
    beam_az = math.degrees(math.atan2(east, north))
    beam_el = math.degrees(math.asin(max(-1.0, min(1.0, up))))
    return beam_az, beam_el


def offset_deg(
    azimuth_deg: float, elevation_deg: float, squint: float, bearing_deg: float
) -> tuple[float, float]:
    """(dAz, dEl) in degrees of one outer beam from the look direction; dAz wrapped (D7)."""
    beam_az, beam_el = beam_direction_deg(azimuth_deg, elevation_deg, squint, bearing_deg)
    return wrap_half_turn_deg(beam_az - azimuth_deg), beam_el - elevation_deg


def _i16_mdeg(field: str, angle_deg: float) -> int:
    value = geometry.to_mdeg(angle_deg)
    if not -I16_LIMIT_MDEG <= value < I16_LIMIT_MDEG:
        raise RxOffsetOutOfRange(field, value)
    return value


def rx_cluster(
    azimuth_deg: float, elevation_deg: float, beam: BeamConfig, n_rx: int
) -> tuple[RxEntry, ...]:
    """The first `n_rx` entries of the cluster about a look direction: centre, then the ring."""
    if not 1 <= n_rx <= MAX_CLUSTER_BEAMS:
        raise CompileInputInvalid(None, "n_rx", f"must be 1..{MAX_CLUSTER_BEAMS}, got {n_rx}")
    squint = squint_deg(beam)
    entries = [RxEntry(0, 0)]
    for index in range(n_rx - 1):
        d_az, d_el = offset_deg(azimuth_deg, elevation_deg, squint, index * BEARING_STEP_DEG)
        entries.append(RxEntry(_i16_mdeg("az_off_mdeg", d_az), _i16_mdeg("el_off_mdeg", d_el)))
    return tuple(entries)
