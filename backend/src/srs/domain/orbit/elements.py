"""The TLE element set: checksum, Alpha-5 catalogue number, epoch and identity (P02 T1).

Ported from DATS_Samay_Scheduler/backend/src/dats_samay/domain/model/orbit.py (RULES R1.6):
`OrbitGrade` / `GradeKind` (a Samay planner feature) are dropped, time is plain int64 microseconds
UTC and invariant errors name their field. Direct construction re-checks everything, so a
hand-built set can never disagree with its own lines.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from srs.domain.errors import InvariantError
from srs.domain.time.units import US_PER_SECOND

TLE_LINE_LEN = 69  # NORAD two-line element format: 69 columns, the last one is the checksum
CHECKSUM_MOD = 10  # modulo-10 checksum of columns 1-68 (NORAD TLE format)
NORAD_FIELD = slice(2, 7)  # columns 3-7: catalogue number, both lines
EPOCH_YEAR_FIELD = slice(18, 20)
EPOCH_DAY_FIELD = slice(20, 32)
_NORAD_FIELD_LEN = 5
_ALPHA5_LETTERS = "ABCDEFGHJKLMNPQRSTUVWXYZ"  # I and O are skipped (Space-Track Alpha-5)
_ALPHA5_FIRST = 10  # A = 10, so A0001 = 100001
_ALPHA5_BASE = 10_000
# Two-digit TLE years: 57-99 are 19xx, 00-56 are 20xx (NORAD convention; Sputnik was 1957).
_YEAR_PIVOT = 57
_SECONDS_PER_DAY = 86_400
_US_PER_DAY = _SECONDS_PER_DAY * US_PER_SECOND
_UNIX_EPOCH = datetime(1970, 1, 1, tzinfo=UTC)


def tle_checksum(line: str) -> int:
    """Modulo-10 checksum of the first 68 columns: digits count, '-' counts 1, else 0."""
    total = sum(int(c) if c.isdigit() else 1 if c == "-" else 0 for c in line[: TLE_LINE_LEN - 1])
    return total % CHECKSUM_MOD


def normalise_lines(line1: str, line2: str) -> str:
    return line1.rstrip() + "\n" + line2.rstrip()


def orbit_id_of(line1: str, line2: str) -> str:
    """sha256 of the normalised lines: the same TLE always has the same id."""
    return hashlib.sha256(normalise_lines(line1, line2).encode("ascii")).hexdigest()


def tle_epoch_us(line1: str) -> int:
    """Epoch of a TLE (columns 19-32, yyddd.dddddddd) as UTC microseconds, in integers only."""
    year2 = int(line1[EPOCH_YEAR_FIELD])
    year = 1900 + year2 if year2 >= _YEAR_PIVOT else 2000 + year2
    whole_day, fraction = line1[EPOCH_DAY_FIELD].strip().split(".")
    start = datetime(year, 1, 1, tzinfo=UTC) + timedelta(days=int(whole_day) - 1)
    scale: int = 10 ** len(fraction)
    fraction_us = int(fraction) * _US_PER_DAY // scale
    start_us: int = (start - _UNIX_EPOCH) // timedelta(microseconds=1)
    return start_us + fraction_us


def decode_norad(field: str) -> int:
    """Catalogue number from the 5-column field; Alpha-5 letters stand for 10..33 (J-Z skip I, O).

    `A0001` -> 100001. I and O are not valid leading letters (they look like 1 and 0), so the
    Space-Track Alpha-5 scheme never uses them. Raises ValueError otherwise.
    """
    if len(field) != _NORAD_FIELD_LEN:
        raise ValueError(f"NORAD field must be {_NORAD_FIELD_LEN} columns: {field!r}")
    head, tail = field[0], field[1:]
    if head.isdigit() or head == " ":
        if not field.strip().isdigit():  # numeric ids are right-aligned, padded with spaces
            raise ValueError(f"NORAD field is not a number: {field!r}")
        return int(field)
    if not tail.isdigit():
        raise ValueError(f"NORAD field has non-digits after the first column: {field!r}")
    if head not in _ALPHA5_LETTERS:
        raise ValueError(f"NORAD field {field!r} starts with an invalid Alpha-5 letter")
    return (_ALPHA5_FIRST + _ALPHA5_LETTERS.index(head)) * _ALPHA5_BASE + int(tail)


def norad_of(line1: str) -> int:
    return decode_norad(line1[NORAD_FIELD])


def _require(condition: bool, field: str, message: str) -> None:
    if not condition:
        raise InvariantError(field, message)


def check_lines(line1: str, line2: str) -> None:
    """Raise InvariantError unless both lines have the TLE shape, a valid checksum and one id."""
    for number, line in ((1, line1), (2, line2)):
        field = f"line{number}"
        _require(len(line) == TLE_LINE_LEN, field, f"must be {TLE_LINE_LEN} columns")
        _require(line[0] == str(number), field, f"must start with '{number}'")
        _require(
            line[-1].isdigit() and int(line[-1]) == tle_checksum(line),
            field,
            "checksum is wrong",
        )
    _require(line1[NORAD_FIELD] == line2[NORAD_FIELD], "line2", "NORAD id differs from line 1")


@dataclass(frozen=True, slots=True)
class OrbitElementSet:
    """An immutable TLE. Build it with `from_lines`; direct construction re-checks everything."""

    orbit_id: str
    norad_id: int
    line1: str
    line2: str
    epoch_us: int
    source: str
    ingested_at_us: int

    def __post_init__(self) -> None:
        check_lines(self.line1, self.line2)
        _require(self.norad_id == norad_of(self.line1), "norad_id", "does not match the TLE")
        _require(
            self.orbit_id == orbit_id_of(self.line1, self.line2), "orbit_id", "is not the sha256"
        )
        _require(self.epoch_us == tle_epoch_us(self.line1), "epoch_us", "does not match the TLE")

    @classmethod
    def from_lines(
        cls, line1: str, line2: str, source: str, ingested_at_us: int
    ) -> OrbitElementSet:
        """The set of two TLE lines; the caller passes the ingest time (no clock here)."""
        line1, line2 = line1.rstrip(), line2.rstrip()
        try:
            norad_id = norad_of(line1)
            epoch_us = tle_epoch_us(line1)
        except ValueError as error:
            raise InvariantError("line1", "is not parseable") from error
        return cls(
            orbit_id_of(line1, line2), norad_id, line1, line2, epoch_us, source, ingested_at_us
        )
