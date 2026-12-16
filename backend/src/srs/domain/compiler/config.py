"""Compiler configuration: everything `compile_frame` reads, validated once (P05 D6, N-C1).

Same pattern as `tier2.config.Tier2Config`: the domain holds no site, beam or table literal; every
value arrives from `Settings.compiler_config()` (`SRS_COMPILER_*` plus the existing site, beam,
cue, waveform and Tier 2 keys). The one default table kept here is the ICD class byte
(`DEFAULT_ICD_CLASS`), because DEC-028 freezes it in ADR 0005.

Open hardware questions as configuration (never constants): `pointing_frame` (Q-board: absolute
azimuth / elevation, or array-frame angles) and the class byte numbering (Q-board).
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from enum import Enum
from types import MappingProxyType

from srs.domain.compiler.errors import CompilerConfigInvalid
from srs.domain.icd.frame_plan import U8_MAX
from srs.domain.orbit.beam import BeamConfig
from srs.domain.orbit.cue import CueModel
from srs.domain.orbit.site import RadarSite
from srs.domain.orbit.waveform import WaveformTable
from srs.domain.tier2.model import LookClass

# DEC-028 rule 3, ASSUMPTION (Q-board may renumber): the original class, never the promoted rank;
# ICD-02's class 1 is TRACK.
DEFAULT_ICD_CLASS: Mapping[LookClass, int] = MappingProxyType(
    {LookClass.CONFIRM: 0, LookClass.TRACK: 1, LookClass.CUED: 2, LookClass.SEARCH: 3}
)
# DEC-029 rule 4: the wire look_id holds the order in 8 bits, so a frame has at most 256 looks.
ORDER_BITS = 8
LOOK_ORDER_LIMIT = 1 << ORDER_BITS


class PointingFrame(Enum):
    """What the transmit angles are measured from (Q-board). Only the absolute frame is built."""

    ABSOLUTE_AZEL = (
        "ABSOLUTE_AZEL"  # azimuth clockwise from true north, elevation above the horizon
    )


def pointing_frame_of(text: str) -> PointingFrame:
    """The frame named by configuration; anything not built yet is refused at start-up."""
    try:
        return PointingFrame(text)
    except ValueError as error:
        known = [frame.value for frame in PointingFrame]
        raise CompilerConfigInvalid(
            "pointing_frame", f"must be one of {known} (Q-board), got {text!r}"
        ) from error


@dataclass(frozen=True, slots=True)
class CompilerConfig:
    """Site, tables and limits of the compiler; frozen and validated at construction."""

    radar_site: RadarSite
    waveforms: WaveformTable
    beam: BeamConfig
    cue_model: CueModel
    class_bytes: Mapping[LookClass, int]
    max_rx_per_frame: int
    pointing_frame: PointingFrame = PointingFrame.ABSOLUTE_AZEL

    def __post_init__(self) -> None:
        if set(self.class_bytes) != set(LookClass):
            raise CompilerConfigInvalid("class_bytes", "must give a byte for every look class")
        values = list(self.class_bytes.values())
        if any(not 0 <= value <= U8_MAX for value in values) or len(set(values)) != len(values):
            raise CompilerConfigInvalid("class_bytes", f"must be distinct values in 0..{U8_MAX}")
        if not 1 <= self.max_rx_per_frame <= LOOK_ORDER_LIMIT:
            raise CompilerConfigInvalid(
                "max_rx_per_frame",
                f"must be in 1..{LOOK_ORDER_LIMIT} (8 order bits of the wire look_id, DEC-029)",
            )

    def class_byte(self, cls: LookClass) -> int:
        """The ICD `class` byte of the **original** class (DEC-027, DEC-028 rule 3)."""
        return self.class_bytes[cls]
