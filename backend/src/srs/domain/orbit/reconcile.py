"""Reconcile and dedupe element sets: the newest epoch per NORAD id wins (P02 T4).

Ported in idea from DATS_Samay_Scheduler `domain/ephemeris/tle.py::dedupe_newest` and the Sutra
`task_reconciler.py` (RULES R1.6; no Celery, no DB). Every loser is reported with one stable
reason instead of vanishing, so an ingest log can say why a TLE was not used.

Ordering is deterministic (RULES R3.9): the winner of one NORAD id is the largest
(epoch, ingested_at, orbit_id) key, so the same inputs in any order give the same output;
`kept` is sorted by NORAD id and `ignored` by (NORAD id, epoch, ingested_at, orbit_id).
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from enum import StrEnum

from srs.domain.orbit.elements import OrbitElementSet


class IgnoredReason(StrEnum):
    """Why an element set was not kept. The values are stable codes for logs and the API."""

    OLDER_EPOCH = "OLDER_EPOCH"
    DUPLICATE_EPOCH = "DUPLICATE_EPOCH"


@dataclass(frozen=True, slots=True)
class IgnoredTle:
    orbit: OrbitElementSet
    reason: IgnoredReason
    superseded_by: str  # orbit_id of the kept set


@dataclass(frozen=True, slots=True)
class Reconciled:
    kept: tuple[OrbitElementSet, ...]
    ignored: tuple[IgnoredTle, ...]


def _sort_key(orbit: OrbitElementSet) -> tuple[int, int, int, str]:
    return (orbit.norad_id, orbit.epoch_us, orbit.ingested_at_us, orbit.orbit_id)


def _reason(loser: OrbitElementSet, winner: OrbitElementSet) -> IgnoredReason:
    return (
        IgnoredReason.OLDER_EPOCH
        if loser.epoch_us < winner.epoch_us
        else IgnoredReason.DUPLICATE_EPOCH
    )


def reconcile_newest(orbits: Iterable[OrbitElementSet]) -> Reconciled:
    """Keep the newest epoch of each NORAD id; ignore every other set with a reason."""
    ordered = sorted(orbits, key=_sort_key)
    winner_index: dict[int, int] = {}
    for index, orbit in enumerate(ordered):  # ascending rank per NORAD id: the last one wins
        winner_index[orbit.norad_id] = index
    ignored = tuple(
        IgnoredTle(
            orbit,
            _reason(orbit, ordered[winner_index[orbit.norad_id]]),
            ordered[winner_index[orbit.norad_id]].orbit_id,
        )
        for index, orbit in enumerate(ordered)
        if index != winner_index[orbit.norad_id]
    )
    return Reconciled(
        tuple(ordered[winner_index[norad]] for norad in sorted(winner_index)), ignored
    )
