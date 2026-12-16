"""What the compiler needs beside a `FramePack`: the geometry of each look (P05 D6, D10).

`FramePack` carries only ids, class, offset, dwell and n_rx; the target, its waveform and pulse
count come beside it, keyed by the **demand id** (`PlacedLook.look_id`). The task id and the class
are on the `PlacedLook` already, so a spec does not repeat them. `TargetGeometry` is the one
handle to a target (D10): pointing and the last-guard `SampleFn` are both built from it, so one
orbit serves both, and the compiler stays behind the `Propagator` port (A4).
"""

from __future__ import annotations

from dataclasses import dataclass

from srs.domain.orbit.elements import OrbitElementSet
from srs.domain.orbit.ports import Propagator
from srs.domain.orbit.site import Site


@dataclass(frozen=True, slots=True, eq=False)
class TargetGeometry:
    """One target seen from one site: the propagator port, its element set and the site."""

    propagator: Propagator
    orbit: OrbitElementSet
    site: Site


@dataclass(frozen=True, slots=True, eq=False)
class LookSpec:
    """The geometry of one look: `waveform_id` and `n_pulses` fix its dwell (one dwell source).

    `gate_half_length_m` None means the table's half-length (ICD-02: +-20 km); the cue evaluation
    reads the TLE epoch from `target.orbit`.
    """

    target: TargetGeometry
    waveform_id: int
    n_pulses: int
    gate_half_length_m: float | None = None
