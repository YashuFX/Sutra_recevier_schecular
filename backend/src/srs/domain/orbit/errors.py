"""Typed errors of the orbit area (RULES R3.6).

Ported from DATS_Samay_Scheduler/backend/src/dats_samay/domain/errors.py (`OrbitError`)
(RULES R1.6), on P01's `DomainError` base.
"""

from __future__ import annotations

from srs.domain.errors import DomainError


class OrbitError(DomainError):
    """SGP4 refused a state (library error code 1..6) or the element set cannot be used.

    The code is the sgp4 library code and is never swallowed: the caller flags the satellite
    invalid and plans nothing for it (GT PHY-04, error codes 3 and 4 of the Vallado set).
    """

    def __init__(self, code: int, message: str, *, norad_id: int | None = None) -> None:
        super().__init__(f"SGP4 error {code}: {message}")
        self.code = code
        self.norad_id = norad_id


class WaveformTableInvalid(DomainError):  # noqa: N818 -- the name states the condition
    """A waveform class or the table breaks a stated rule (P04 D1: DEC-023, P-N4, N-B3).

    Raised when the object is built, so no dwell is ever computed from an unusable table.
    """

    def __init__(self, field: str, message: str) -> None:
        super().__init__(f"{field}: {message}")
        self.field = field


class RangeBeyondTable(DomainError):  # noqa: N818 -- a condition, named like T0Invalid's reasons
    """No waveform class holds the selection range (R(t) + gate half-length) of a look (N-B2)."""

    def __init__(self, selection_range_m: float, limit_m: float) -> None:
        super().__init__(
            f"selection range {selection_range_m:.1f} m is beyond the largest class {limit_m:.1f} m"
        )
        self.selection_range_m = selection_range_m
        self.limit_m = limit_m


class UnknownWaveform(DomainError):  # noqa: N818 -- a lookup miss, not an "Error" of a call
    """A `waveform_id` that is not in the table."""

    def __init__(self, waveform_id: int) -> None:
        super().__init__(f"waveform_id {waveform_id} is not in the table")
        self.waveform_id = waveform_id


class GateInBlindRange(DomainError):  # noqa: N818 -- a physical condition (N-B3)
    """A receive gate opens before the transmitter has stopped and the receiver recovered."""

    def __init__(self, gate_start_m: float, blind_range_m: float) -> None:
        super().__init__(
            f"gate_start {gate_start_m:.1f} m is inside the blind range {blind_range_m:.1f} m"
        )
        self.gate_start_m = gate_start_m
        self.blind_range_m = blind_range_m


class GateBeyondClass(DomainError):  # noqa: N818 -- a physical condition (PC-P3b, DEC-029 rule 3)
    """A receive gate ends beyond the range window of its waveform class."""

    def __init__(self, gate_end_m: float, class_r_max_m: float) -> None:
        super().__init__(
            f"gate_end {gate_end_m:.1f} m is beyond the class window {class_r_max_m:.1f} m"
        )
        self.gate_end_m = gate_end_m
        self.class_r_max_m = class_r_max_m


class BeamConfigInvalid(DomainError):  # noqa: N818 -- the name states the condition (T1-02 style)
    """The beamwidth is not one of the configured options (DEC-024) or the TX one is unusable."""

    def __init__(self, field: str, message: str) -> None:
        super().__init__(f"{field}: {message}")
        self.field = field
