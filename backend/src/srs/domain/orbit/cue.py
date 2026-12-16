"""Cue box: how wide to search around a predicted position, growing with TLE age (P02 T4).

New code (the Sutra `event_planner/cue.py` only gave the idea: a box re-centred on the
prediction at the look's mid-time; its tiling is Tier 2, P04). GT_PHYSICS PHY-23 fixes the
geometry: half-angle = atan(k * sigma_along / R).

ASSUMPTION (configuration, `srs.core.settings`): k and the growth of the along-track one-sigma
error with TLE age are not fixed by any golden. The model is linear in age,
sigma(age) = sigma_epoch + growth * age. Its defaults (k 3, 1 km at epoch, 1 km/day) are an
order-of-magnitude reading of kilometre-class SGP4 along-track error, valid for roughly 500-900 km
altitude; below about 450 km (ISS class) or in high solar activity the age-squared (drag) term
dominates after 1-3 days and a linear model can under-estimate by a factor of several, and above
about 1000 km it is pessimistic (Physics sign-off P02, F-03). The model therefore has an
age-squared term, sigma(age) = sigma0 + sigma1 age + sigma2 age^2, whose default is 0 (P04 D3:
PHY-23 and every P02 test are unchanged); calibrating the three from residuals is P10.

DEGRADED (P04 D3, Physics P-N6, N-C5). A cue is flagged, not refused: Tier 2 may still place it,
the explanation says so, and P10 must not read a miss on a DEGRADED cue as a track loss. It is
evaluated **per look**, with age = t_look - TLE epoch and R = the predicted range at that look,
because the same cue can be fine at a 1500 km entry and degraded at the 450 km culmination. The
rule is geometric: the k-sigma box no longer fits what one beam position covers,
atan(k sigma(age) / R) > coverage radius (`beam.coverage_radius_deg`). `stale_age_us` is only a
backstop (ASSUMPTION 3 days, "for perigee below 500 km", Physics; too loose at 1 deg beamwidth).
The literature this was recalled from (Vallado and Cefola, AAS 12-202, 2012; Flohrer et al.,
AMOS 2008) is UNVERIFIED (from memory; not looked up): do not read it as a source. The age is
never negative: an element set from the future (clock skew) is treated as age 0.

GATE_TOO_SHORT (P05 D4 / D15, DEC-029 rule 3). The ICD range gate is `[R_mid - h, R_mid + h]` about
the **mid-dwell** range with h the gate half-length, and the waveform class holds only that window,
so the gate may not be widened. It is too short for the cue when the k-sigma along-track box plus
the range walk of the target during the dwell no longer fits inside h:
k sigma + |rho_dot| D / 2 > h (rho_dot from the mid-dwell `Pointing`; the second-order term
rho_ddot D^2 / 8 stays below 1 m and is ignored). The conservative reading takes the whole box as
range extent (no |rho_dot| / v projection). At h 20 km, k 3, rho_dot 7 km/s and D 134 760 us the
walk is 471.7 m and the sigma limit 6 509 m (6 667 m at rho_dot 0).
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from enum import Enum

from srs.domain.errors import InvariantError
from srs.domain.time.units import US_PER_DAY, US_PER_SECOND

HALF_DWELL = 0.5  # the target walks +-|rho_dot| D / 2 about the mid-dwell range


@dataclass(frozen=True, slots=True)
class CueModel:
    """k-sigma cue box; the along-track error grows as sigma0 + sigma1 age + sigma2 age^2.

    `sigma_accel_m_per_day2` (sigma2, default 0) is the drag term; `stale_age_us` (None: no
    backstop) is the age above which a cue is DEGRADED whatever the geometry says.
    """

    k: float
    sigma_epoch_m: float
    sigma_growth_m_per_day: float
    sigma_accel_m_per_day2: float = 0.0
    stale_age_us: int | None = None

    def __post_init__(self) -> None:
        if not self.k > 0.0:
            raise InvariantError("k", "must be positive")
        if self.sigma_epoch_m < 0.0:
            raise InvariantError("sigma_epoch_m", "must not be negative")
        if self.sigma_growth_m_per_day < 0.0:
            raise InvariantError("sigma_growth_m_per_day", "must not be negative")
        if self.sigma_accel_m_per_day2 < 0.0:
            raise InvariantError("sigma_accel_m_per_day2", "must not be negative")
        if self.stale_age_us is not None and self.stale_age_us <= 0:
            raise InvariantError("stale_age_us", "must be positive or None")


def tle_age_us(now_us: int, epoch_us: int) -> int:
    """Age of an element set in whole microseconds, never negative."""
    return max(0, now_us - epoch_us)


def sigma_along_m(model: CueModel, age_us: int) -> float:
    """Along-track one-sigma error at a TLE age, metres; non-decreasing in age."""
    age_days = max(0, age_us) / US_PER_DAY
    return (
        model.sigma_epoch_m
        + model.sigma_growth_m_per_day * age_days
        + model.sigma_accel_m_per_day2 * age_days**2
    )


def cue_half_angle_deg(k: float, sigma_m: float, range_m: float) -> float:
    """Half-angle of the cue box, atan(k * sigma / R) in degrees (PHY-23)."""
    if not range_m > 0.0:
        raise InvariantError("range_m", "must be positive")
    if not k > 0.0:
        raise InvariantError("k", "must be positive")
    if sigma_m < 0.0:
        raise InvariantError("sigma_m", "must not be negative")
    return math.degrees(math.atan(k * sigma_m / range_m))


def cue_half_angle_for_age_deg(model: CueModel, age_us: int, range_m: float) -> float:
    """The cue box half-angle of an element set of the given age at the given range."""
    return cue_half_angle_deg(model.k, sigma_along_m(model, age_us), range_m)


class DegradedReason(Enum):
    """Why a cue is flagged DEGRADED (a cue can have both)."""

    BOX_TOO_WIDE = "BOX_TOO_WIDE"  # the k-sigma box is wider than one beam position covers
    STALE_TLE = "STALE_TLE"  # the element set is older than `stale_age_us`
    GATE_TOO_SHORT = "GATE_TOO_SHORT"  # k sigma + the range walk does not fit the gate half-length


@dataclass(frozen=True, slots=True)
class CueEvaluation:
    """The cue box of one look and whether Tier 2 can trust it (a flag, never an exception)."""

    age_us: int
    sigma_m: float
    half_angle_deg: float
    reasons: tuple[DegradedReason, ...]

    @property
    def degraded(self) -> bool:
        return bool(self.reasons)

    @property
    def explanation(self) -> str:
        """Plain text for the plan's explanation; empty when the cue is fine."""
        return ", ".join(reason.value for reason in self.reasons)


@dataclass(frozen=True, slots=True)
class GateWindow:
    """The range gate of a look as the cue sees it: half-length h, mid-dwell rho_dot and dwell."""

    half_length_m: float
    range_rate_mps: float
    dwell_us: int


def range_walk_m(range_rate_mps: float, dwell_us: int) -> float:
    """How far the range moves either side of the mid-dwell value: |rho_dot| D / 2, metres."""
    return abs(range_rate_mps) * (dwell_us / US_PER_SECOND) * HALF_DWELL


def evaluate_cue(
    model: CueModel,
    epoch_us: int,
    t_look_us: int,
    range_m: float,
    coverage_radius_deg: float,
    gate: GateWindow | None = None,
) -> CueEvaluation:
    """The cue box **at one look** and its DEGRADED flag (P04 D3, N-C5; P05 D4 / D15).

    `epoch_us` is the TLE epoch, `t_look_us` the look's mid-dwell, `range_m` the predicted range
    there and `coverage_radius_deg` what one beam position covers. With a `gate` the range gate is
    checked too (`GATE_TOO_SHORT`, module docstring); without it only the angular rule applies
    (P04 behaviour).
    """
    age_us = tle_age_us(t_look_us, epoch_us)
    sigma_m = sigma_along_m(model, age_us)
    half_angle_deg = cue_half_angle_deg(model.k, sigma_m, range_m)
    reasons: list[DegradedReason] = []
    if half_angle_deg > coverage_radius_deg:
        reasons.append(DegradedReason.BOX_TOO_WIDE)
    if model.stale_age_us is not None and age_us > model.stale_age_us:
        reasons.append(DegradedReason.STALE_TLE)
    if gate is not None:
        extent_m = model.k * sigma_m + range_walk_m(gate.range_rate_mps, gate.dwell_us)
        if extent_m > gate.half_length_m:
            reasons.append(DegradedReason.GATE_TOO_SHORT)
    return CueEvaluation(age_us, sigma_m, half_angle_deg, tuple(reasons))
