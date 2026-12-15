"""Frozen fixtures for the orbit tests: golden TLEs T1-T9 and the Vallado SGP4-VER set.

Ported from DATS_Samay_Scheduler/tests/fixtures/orbits.py (RULES R1.6). T1-T9 are copied byte for
byte from Samay (T1-T5 equal loop_dev_plan/golden_tests/GT_PHYSICS.md). The Vallado files are the
AIAA 2006-6753 verification inputs and outputs as shipped with sgp4 2.27 (sha256 in
tests/fixtures/vallado/SHA256SUMS, checked by tests/unit/adapters/orbit/test_fixture_integrity.py).
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from srs.domain.orbit.elements import OrbitElementSet

FIXTURES = Path(__file__).resolve().parent
TLE_DIR = FIXTURES / "tle"
VALLADO_DIR = FIXTURES / "vallado"
STATE_COLUMNS = 7  # tsince, r (3), v (3)

State = tuple[float, tuple[float, ...], tuple[float, ...]]


def load_tle(name: str) -> tuple[str, str]:
    """Line 1 and line 2 of golden fixture `T1`..`T9`."""
    line1, line2 = (TLE_DIR / f"{name}.tle").read_text("ascii").splitlines()
    return line1, line2


def orbit_of(name: str) -> OrbitElementSet:
    """Golden fixture `T1`..`T9` as a validated element set (ingest time 0: tests never read it)."""
    return OrbitElementSet.from_lines(*load_tle(name), source="golden", ingested_at_us=0)


@dataclass(frozen=True)
class ValladoCase:
    """One SGP4-VER satellite: its TLE and the reference states (tsince min, r km, v km/s)."""

    norad: str
    line1: str
    line2: str
    states: tuple[State, ...]


def _reference_sections() -> list[tuple[str, list[State]]]:
    """Parse tcppver.out: a `<norad> xx` header then rows of tsince, x y z, vx vy vz, ..."""
    sections: list[tuple[str, list[State]]] = []
    for raw in (VALLADO_DIR / "tcppver.out").read_text("ascii").splitlines():
        parts = raw.split()
        if len(parts) == 2 and parts[1] == "xx":
            sections.append((parts[0], []))
        elif len(parts) >= STATE_COLUMNS:
            values = [float(v) for v in parts[:STATE_COLUMNS]]
            sections[-1][1].append((values[0], tuple(values[1:4]), tuple(values[4:7])))
    return sections


def vallado_cases() -> list[ValladoCase]:
    """All 33 SGP4-VER satellites in file order (20413 appears twice, with different TLEs)."""
    sections = _reference_sections()
    lines = [
        line
        for line in (VALLADO_DIR / "SGP4-VER.TLE").read_text("ascii").splitlines()
        if line and not line.startswith("#")
    ]
    cases: list[ValladoCase] = []
    for (key, states), line1, line2 in zip(sections, lines[0::2], lines[1::2], strict=True):
        assert int(key) == int(line1[2:7]), (key, line1)
        cases.append(ValladoCase(key, line1[:69], line2[:69], tuple(states)))
    return cases
