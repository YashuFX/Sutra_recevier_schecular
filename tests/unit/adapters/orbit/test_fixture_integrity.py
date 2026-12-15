"""The frozen orbit fixtures are byte for byte the ones the goldens were computed from (P02 T1).

Each directory carries the SHA256SUMS that Samay shipped; a changed or truncated fixture fails
here before it can move a golden. Pure stdlib, no sgp4.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

import pytest
from tests.fixtures.orbits import TLE_DIR, VALLADO_DIR, load_tle

MAX_FIXTURE_BYTES = 500_000  # RULES R7.6: no committed file over 500 kB outside docs/reference
SUMS_FIELDS = 2


def sums_of(directory: Path) -> dict[str, str]:
    rows = (directory / "SHA256SUMS").read_text("ascii").splitlines()
    return {name: digest for digest, name in (row.split() for row in rows if row.strip())}


@pytest.mark.parametrize("directory", [TLE_DIR, VALLADO_DIR], ids=["tle", "vallado"])
def test_every_fixture_matches_its_recorded_sha256(directory: Path) -> None:
    sums = sums_of(directory)
    assert sums
    for name, digest in sums.items():
        content = (directory / name).read_bytes()
        assert hashlib.sha256(content).hexdigest() == digest, name
        assert len(content) < MAX_FIXTURE_BYTES


def test_every_tle_fixture_is_listed_in_the_sums() -> None:
    on_disk = {p.name for p in TLE_DIR.glob("T*.tle")}
    assert on_disk == set(sums_of(TLE_DIR)) == {f"T{n}.tle" for n in range(1, 10)}


def test_t5_is_the_synthetic_550_km_sso_of_the_golden_file() -> None:
    assert load_tle("T5") == (
        "1 90001U 26999A   26306.00000000  .00000000  00000-0  00000-0 0  9992",
        "2 90001  97.5900 234.0000 0001000  90.0000   0.0000 15.05490646    12",
    )
