"""The look builder's pure checks: is the look inside the fence, and inside its class (P04 D2).

New code (nothing to port). A pass task is a window from AOS to LOS; a *look* is one dwell of
`dwell_us` placed in it. Two things the window does not promise, and a look must therefore check:

1. **The fence at mid-dwell (Physics F-04, N-C2).** The pass finder steps 5 s, so a window can
   contain an out-of-fence gap shorter than that (a 1.6 s graze above el_max was merged in the P02
   sweep). The beam is steered once per look and held, to the target at `mid_dwell_us(t, dwell)`,
   the instant `pointing_at` uses; the look is inside the fence when the target is at that
   instant. One sample per look is enough (Physics P3: the graze is far longer than a dwell of
   tens of milliseconds); no sub-look sampling.
2. **The class window (N-B2, second half).** The class of a look was chosen on the range at its
   start and end plus the gate half-length. A look placed elsewhere in the pass, or one whose
   waveform came from the pass R_max, must still satisfy `max(R(t_start), R(t_end)) + gate <=
   class window`, or the last echo of the farthest target in the gate returns after the next pulse.

A look that fails is not built: the builder (P05 / P07) defers it with the reason returned here,
so the explanation stays complete. Range is convex over a pass, so the start and end samples bound
the range of the whole dwell.
"""

from __future__ import annotations

from enum import Enum

import numpy as np

from srs.domain.orbit.ports import SampleFn
from srs.domain.orbit.radar import mid_dwell_us
from srs.domain.orbit.site import RadarSite
from srs.domain.orbit.visibility import in_fence
from srs.domain.orbit.waveform import WaveformTable, selection_range_m, waveform_of


class LookRefusal(Enum):
    """Why the look builder does not build a look; the first failing check wins."""

    OUT_OF_FENCE = "OUT_OF_FENCE"
    CLASS_WINDOW = "CLASS_WINDOW"


def look_in_fence(sample: SampleFn, radar: RadarSite, t_start_us: int, dwell_us: int) -> bool:
    """True when the target is inside the fence at the mid-dwell of the look (D2, N-C2)."""
    one = sample(np.array([mid_dwell_us(t_start_us, dwell_us)], dtype=np.int64))
    return bool(in_fence(one.enu, one.range_m, radar.fence)[0])


def look_in_class_window(
    sample: SampleFn, t_start_us: int, dwell_us: int, waveform_id: int, table: WaveformTable
) -> bool:
    """True when R(t_start) and R(t_end) plus the gate half-length fit the class window (N-B2)."""
    ends = sample(np.array([t_start_us, t_start_us + dwell_us], dtype=np.int64)).range_m
    selection_m = selection_range_m(float(ends[0]), float(ends[1]), table)
    return selection_m <= waveform_of(waveform_id, table).r_max_m


def refuse_look(
    sample: SampleFn,
    radar: RadarSite,
    t_start_us: int,
    dwell_us: int,
    waveform_id: int,
    table: WaveformTable,
) -> LookRefusal | None:
    """None when the look may be built, else the reason it is deferred (D2, N-B2)."""
    if not look_in_fence(sample, radar, t_start_us, dwell_us):
        return LookRefusal.OUT_OF_FENCE
    if not look_in_class_window(sample, t_start_us, dwell_us, waveform_id, table):
        return LookRefusal.CLASS_WINDOW
    return None
