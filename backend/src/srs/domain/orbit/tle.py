"""TLE ingest: 2LE/3LE text to validated element sets, one stable reason per rejected record.

Ported from DATS_Samay_Scheduler/backend/src/dats_samay/domain/ephemeris/tle.py (RULES R1.6).
A record is a line starting `1 ` followed by a line starting `2 `; any other non-blank line in
front of it is the optional name line of a 3LE (Space-Track writes `0 NAME`). Every record is
either accepted or rejected with one stable reason, and a bad record never stops the batch.
The domain reads no clock: the caller passes `source` and `ingested_at_us`.

Not here: "newest epoch per satellite wins" (Samay's `dedupe_newest`) is the reconcile step of
P02 T4 (`domain/orbit/reconcile.py`), so `accepted` keeps every valid record in input order.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from enum import StrEnum

from srs.domain.errors import InvariantError
from srs.domain.orbit.elements import (
    EPOCH_DAY_FIELD,
    NORAD_FIELD,
    TLE_LINE_LEN,
    OrbitElementSet,
    decode_norad,
    tle_checksum,
)

_LINE1_MARK = "1 "
_LINE2_MARK = "2 "
# Line 2 columns 9-16 inclination, 18-25 RAAN, 27-33 eccentricity (decimal point implied, still a
# number), 53-63 mean motion: each must parse as a float (NORAD TLE format).
_LINE2_NUMERIC_FIELDS = (slice(8, 16), slice(17, 25), slice(26, 33), slice(52, 63))
_MEAN_MOTION_FIELD = slice(52, 63)
EPOCH_DAY_MIN = 1.0
EPOCH_DAY_MAX = 366.99999999  # day-of-year with fraction; 8 decimals is the TLE field width


class TleRejectReason(StrEnum):
    """Why one record was refused. The values are stable codes for logs and the API."""

    FORMAT = "FORMAT"
    BAD_NORAD = "BAD_NORAD"
    NORAD_MISMATCH = "NORAD_MISMATCH"
    CHECKSUM = "CHECKSUM"


@dataclass(frozen=True, slots=True)
class TleReject:
    reason: TleRejectReason
    line1: str
    line2: str


@dataclass(frozen=True, slots=True)
class TleBatch:
    """Result of one ingest: every valid record and every reject, both in input order."""

    accepted: tuple[OrbitElementSet, ...]
    rejected: tuple[TleReject, ...]


def _format_ok(line1: str, line2: str) -> bool:
    if len(line1) != TLE_LINE_LEN or len(line2) != TLE_LINE_LEN:
        return False
    if not (line1.startswith(_LINE1_MARK) and line2.startswith(_LINE2_MARK)):
        return False
    if not (line1[-1].isdigit() and line2[-1].isdigit()):
        return False
    try:
        for field in _LINE2_NUMERIC_FIELDS:
            float(line2[field])
    except ValueError:
        return False
    return _values_ok(line1, line2)


def _values_ok(line1: str, line2: str) -> bool:
    """Epoch day-of-year in 1..366.99999999 and a non-zero mean motion."""
    try:
        epoch_day = float(line1[EPOCH_DAY_FIELD])
        mean_motion = float(line2[_MEAN_MOTION_FIELD])
    except ValueError:
        return False
    return EPOCH_DAY_MIN <= epoch_day <= EPOCH_DAY_MAX and mean_motion > 0.0


def check_pair(line1: str, line2: str) -> TleRejectReason | None:
    """First failing check, in a fixed order, or None. NORAD is checked before the checksum."""
    if not _format_ok(line1, line2):
        return TleRejectReason.FORMAT
    try:
        norad1 = decode_norad(line1[NORAD_FIELD])
        norad2 = decode_norad(line2[NORAD_FIELD])
    except ValueError:
        return TleRejectReason.BAD_NORAD
    if norad1 != norad2:
        return TleRejectReason.NORAD_MISMATCH
    if any(int(line[-1]) != tle_checksum(line) for line in (line1, line2)):
        return TleRejectReason.CHECKSUM
    return None


def _records(text: str) -> Iterator[tuple[str, str]]:
    """Yield (line1, line2) pairs; an unpaired `1 ` line comes out with an empty line 2."""
    lines = [raw.rstrip() for raw in text.splitlines() if raw.strip()]
    index = 0
    while index < len(lines):
        line = lines[index]
        following = lines[index + 1] if index + 1 < len(lines) else ""
        if line.startswith(_LINE1_MARK) and following.startswith(_LINE2_MARK):
            yield line, following
            index += 2
        elif line.startswith(_LINE1_MARK):
            yield line, ""
            index += 1
        else:
            index += 1  # a name line, or stray text outside a record


def parse_tle_text(text: str, source: str, ingested_at_us: int) -> TleBatch:
    """Parse and validate 2LE or 3LE text; a bad record is rejected and the batch goes on."""
    accepted: list[OrbitElementSet] = []
    rejected: list[TleReject] = []
    for line1, line2 in _records(text):
        reason = check_pair(line1, line2)
        if reason is None:
            try:
                accepted.append(OrbitElementSet.from_lines(line1, line2, source, ingested_at_us))
            except InvariantError:
                reason = TleRejectReason.FORMAT
        if reason is not None:
            rejected.append(TleReject(reason, line1, line2))
    return TleBatch(tuple(accepted), tuple(rejected))
