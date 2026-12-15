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
about 1000 km it is pessimistic (Physics sign-off P02, F-03). Planned: an age-squared term
(default 0) and a stale-TLE rule before P04 sizes tiling, calibrated from track residuals (P10).
The literature this was recalled from (Vallado and Cefola, AAS 12-202, 2012; Flohrer et al.,
AMOS 2008) is UNVERIFIED (from memory; not looked up): do not read it as a source. The age is
never negative: an element set from the future (clock skew) is treated as age 0.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from srs.domain.errors import InvariantError
from srs.domain.time.units import US_PER_DAY


@dataclass(frozen=True, slots=True)
class CueModel:
    """k-sigma cue box with a linear along-track error growth."""

    k: float
    sigma_epoch_m: float
    sigma_growth_m_per_day: float

    def __post_init__(self) -> None:
        if not self.k > 0.0:
            raise InvariantError("k", "must be positive")
        if self.sigma_epoch_m < 0.0:
            raise InvariantError("sigma_epoch_m", "must not be negative")
        if self.sigma_growth_m_per_day < 0.0:
            raise InvariantError("sigma_growth_m_per_day", "must not be negative")


def tle_age_us(now_us: int, epoch_us: int) -> int:
    """Age of an element set in whole microseconds, never negative."""
    return max(0, now_us - epoch_us)


def sigma_along_m(model: CueModel, age_us: int) -> float:
    """Along-track one-sigma error at a TLE age, metres; non-decreasing in age."""
    age_days = max(0, age_us) / US_PER_DAY
    return model.sigma_epoch_m + model.sigma_growth_m_per_day * age_days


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
