"""Test-only ISO text <-> int64 UTC microseconds (the domain parses no ISO text, P02 notes).

Ported in shape from DATS_Samay_Scheduler/backend/src/dats_samay/domain/types.py (`iso_to_us`,
`us_to_iso`; RULES R1.6): exact integer arithmetic, no float seconds.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

EPOCH = datetime(1970, 1, 1, tzinfo=UTC)
ONE_US = timedelta(microseconds=1)


def iso_to_us(text: str) -> int:
    """UTC microseconds of an ISO-8601 instant with a `Z` or an explicit offset."""
    parsed = datetime.fromisoformat(text)
    if parsed.tzinfo is None:
        raise ValueError(f"no UTC offset in {text!r}")
    return (parsed - EPOCH) // ONE_US


def us_to_iso(t_us: int) -> str:
    """`YYYY-MM-DDTHH:MM:SS.ffffffZ` for a microsecond instant."""
    return (EPOCH + timedelta(microseconds=t_us)).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
