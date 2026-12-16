"""Beamwidth configuration and the angular radius one beam position covers (P04 D5, DEC-024).

New code (Sutra only names the options: `feat_yash_2609` "beam width 1 / 3 / 5 deg").

The beamwidth is configuration: exactly 1, 3 or 5 degrees, default 3 (DEC-024); any other value
is a typed error at start-up. The 7-beam RX cluster is a centre beam plus six neighbours at
sqrt(3) r = 0.866 bw (r = bw / 2, `CLUSTER_SQUINT_BEAMWIDTHS`); the union of their -3 dB circles
covers radius 2 r = bw with no hole (`CLUSTER_RADIUS_BEAMWIDTHS`, the coverage radius, P04
PHASE-CHECK PC-P1, FND-020). The TX footprint covers half its beamwidth. A cue box is searched
with one look only when it fits the smaller of the two (Physics P-N5, N-C4):

    coverage_radius = min(beamwidth, tx_beamwidth / 2)

`tx_beamwidth` defaults to `beamwidth`: TX-limited, radius bw / 2, the conservative choice. The
largest one-sigma along-track error whose k-sigma box a single beam position still holds at range
R is sigma_max = R tan(radius) / k (P02 PHASE-CHECK table A: 8.7 km at 1000 km for 3 deg
TX-limited, 17.5 km when the TX beam is 6 deg or wider). Cluster spacing, cue and tiling sizes and
(P10) the revisit sigma <= 0.05 bw read the value from here, never from a literal.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from srs.domain.errors import InvariantError
from srs.domain.orbit.errors import BeamConfigInvalid

ALLOWED_BEAMWIDTHS_DEG = (1.0, 3.0, 5.0)  # DEC-024, confirmed by the user 2026-12-15
CLUSTER_RADIUS_BEAMWIDTHS = 1.0  # the 7-beam cluster covers one beamwidth from its centre (2 r)
# Centre to each outer beam, true angle: the hex spacing sqrt(3) r with r = bw / 2 whose -3 dB
# circles cover radius 2 r with no hole (DEC-029 rule 1; spacing = bw would leave holes).
CLUSTER_SQUINT_BEAMWIDTHS = math.sqrt(3) / 2
TX_RADIUS_FRACTION = 0.5  # a TX footprint covers half its beamwidth either side


@dataclass(frozen=True, slots=True)
class BeamConfig:
    """RX beamwidth (one of DEC-024's options) and TX beamwidth (any positive angle)."""

    beamwidth_deg: float
    tx_beamwidth_deg: float

    def __post_init__(self) -> None:
        if self.beamwidth_deg not in ALLOWED_BEAMWIDTHS_DEG:
            raise BeamConfigInvalid(
                "beamwidth_deg",
                f"must be one of {ALLOWED_BEAMWIDTHS_DEG} (DEC-024), got {self.beamwidth_deg!r}",
            )
        if not (math.isfinite(self.tx_beamwidth_deg) and self.tx_beamwidth_deg > 0.0):
            raise BeamConfigInvalid(
                "tx_beamwidth_deg", f"must be a positive number, got {self.tx_beamwidth_deg!r}"
            )


def coverage_radius_deg(config: BeamConfig) -> float:
    """Radius one beam position covers: the smaller of the RX cluster and the TX footprint."""
    cluster_deg = CLUSTER_RADIUS_BEAMWIDTHS * config.beamwidth_deg
    tx_deg = TX_RADIUS_FRACTION * config.tx_beamwidth_deg
    return min(cluster_deg, tx_deg)


def max_covered_sigma_m(config: BeamConfig, range_m: float, k: float) -> float:
    """The largest along-track sigma whose k-sigma cue box one beam holds at `range_m`."""
    if not range_m > 0.0:
        raise InvariantError("range_m", "must be positive")
    if not k > 0.0:
        raise InvariantError("k", "must be positive")
    return range_m * math.tan(math.radians(coverage_radius_deg(config))) / k
