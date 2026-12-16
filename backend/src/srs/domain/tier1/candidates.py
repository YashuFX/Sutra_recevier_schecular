"""Tier 1 candidates from P02 pass windows (P03 T5).

One `Tier1Task` per accepted `PassWindow`: need = AOS (the first whole millisecond inside the
fence, a P02 ASSUMPTION; the earliest look may be later, P04), end = LOS, deadline urgency from
`aos_us - now_us`. A first detection after AOS is expected, not a scheduling miss: the entry is
the worst-SNR edge (1100-2000 km, N8).

- `starts_in_view` (already in view at the window start): due at once, need = now (capped at the
  end); its AOS is the search-window edge, not a fence crossing (T0).
- `ends_in_view` (still in view at the window end): its LOS is unknown, `end_us` is the window end
  and the task keeps its budget until the next cycle re-searches (S1 handoff).
- `PassWindow.tca_us` is the minimum off-boresight angle, not the closest approach (Physics F-05):
  nothing here ranks by it.

**Dwell (N6, DEC-023, P04 D6).** The dwell comes from the waveform table, the same function
Tier 2 places its looks with (`domain.orbit.waveform`): with no `policy.dwell_us` the task is
charged **at R_max of its pass**, `dwell_us(select_waveform(R_max + gate half-length), n_pulses)`,
i.e. `n_pulses x PRI` of the smallest class that holds the farthest point of the pass plus the
receive gate (N-B2). A class is a range window, so the charge is at least n x ceil(2 R_max / c)
(10 x 13343 = 133430 us at 2000 km with a class that ends there) and up to one class width more
(P3-N14: class granularity costs capacity). A given `policy.dwell_us` shorter than the table dwell
is refused (`InvariantError`): a dwell that loses the last echo of the farthest target must not be
planned. The golden 133300 us dwells are inputs of T1-04 only.

**Task id.** The first 63 bits of `sha256("{norad_id}:{aos_us}")`: deterministic, positive, and it
fits a signed bigint. ASSUMPTION: a pass already in view has its AOS at the search-window edge, so
the same pass gets a different id in the next cycle; P07 must match such a task by `norad_id` and
overlapping window before it inserts a row.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass

from srs.domain.errors import InvariantError
from srs.domain.orbit.pass_finder import PassSearch, PassWindow
from srs.domain.orbit.waveform import WaveformTable, look_waveform
from srs.domain.tier1.config import Priority, Tier1Config
from srs.domain.tier1.score import ScoreInputs, score_task
from srs.domain.tier1.task import Tier1Task

TASK_ID_BITS = 63  # a positive signed bigint (MySQL BIGINT)
TASK_ID_BYTES = 8


def task_id_of(norad_id: int, aos_us: int) -> int:
    """Deterministic task id from (norad_id, aos_us): the first 63 bits of its sha256."""
    digest = hashlib.sha256(f"{norad_id}:{aos_us}".encode("ascii")).digest()
    return int.from_bytes(digest[:TASK_ID_BYTES], "big") >> (TASK_ID_BYTES * 8 - TASK_ID_BITS)


@dataclass(frozen=True, slots=True)
class CandidatePolicy:
    """What a pass task takes from the operator, not from the pass.

    `dwell_us` None means "sized at R_max of the pass from `waveforms`" (N6, D6). `last_seen_us`
    None is a fresh object (revisit urgency 0, N3).
    """

    priority: Priority
    revisit_us: int
    n_pulses: int
    waveforms: WaveformTable
    dwell_us: int | None = None
    mission_importance: float | None = None
    last_seen_us: int | None = None

    def __post_init__(self) -> None:
        if self.revisit_us <= 0 or self.n_pulses <= 0:
            raise InvariantError("policy", "revisit_us and n_pulses must be > 0")
        if self.dwell_us is not None and self.dwell_us <= 0:
            raise InvariantError("dwell_us", "must be > 0")
        if self.dwell_us is not None and self.dwell_us > self.revisit_us:
            raise InvariantError("dwell_us", "must not exceed revisit_us (P04 D9)")


def table_dwell_us(window: PassWindow, n_pulses: int, waveforms: WaveformTable) -> int:
    """The dwell Tier 1 charges for a pass: the waveform table at R_max + the gate (P04 D6)."""
    return look_waveform(window.aos_range_m, window.los_range_m, n_pulses, waveforms)[1]


def _dwell_us(policy: CandidatePolicy, window: PassWindow) -> int:
    floor_us = table_dwell_us(window, policy.n_pulses, policy.waveforms)
    if policy.dwell_us is None:
        return floor_us
    if policy.dwell_us < floor_us:
        raise InvariantError(
            "dwell_us", f"{policy.dwell_us} us is below the DEC-023 table dwell {floor_us} us"
        )
    return policy.dwell_us


def _need_us(window: PassWindow, now_us: int) -> int:
    if window.starts_in_view:
        return min(max(window.aos_us, now_us), window.los_us)
    return window.aos_us


def task_from_pass(
    norad_id: int, window: PassWindow, now_us: int, policy: CandidatePolicy, config: Tier1Config
) -> Tier1Task:
    need_us = _need_us(window, now_us)
    inputs = ScoreInputs(
        priority=policy.priority,
        need_us=need_us,
        mission_importance=policy.mission_importance,
        revisit_us=policy.revisit_us,
        last_seen_us=policy.last_seen_us,
    )
    return Tier1Task(
        task_id=task_id_of(norad_id, window.aos_us),
        score=score_task(inputs, now_us, config),
        need_us=need_us,
        end_us=window.los_us,
        dwell_us=_dwell_us(policy, window),
        revisit_us=policy.revisit_us,
    )


def tasks_from_passes(
    norad_id: int, search: PassSearch, now_us: int, policy: CandidatePolicy, config: Tier1Config
) -> tuple[Tier1Task, ...]:
    """One task per accepted window, in window order; `search.rejected` (SHORT_PASS) are not tasks.

    `config` is an addition to the phase-file signature: the score needs the weights, the priority
    values and the horizon (N3: the caller attaches the score).
    """
    return tuple(task_from_pass(norad_id, w, now_us, policy, config) for w in search.passes)
