"""P02 demo: TLE to radar geometry, checked against the golden values (GT_PHYSICS).

Run: uv run python -I scripts/demo_p02_orbit.py     (exit 0 only if every value is in tolerance)

It calls only `srs.domain.orbit` (pass finder, radar, cue) through the product Skyfield propagator.
The expected values are copied from loop_dev_plan/golden_tests/GT_PHYSICS.md (PHY-10, 13, 14,
20..25); the script lives in `scripts/` because ruff T20 bans `print` elsewhere (RULES R3.2).
`-I` keeps the working directory off sys.path, so the test fixtures are not importable: the TLE
text is read from tests/fixtures/tle (byte for byte the GT_PHYSICS T4 / T5) next to this script.
"""

from __future__ import annotations

import math
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

import numpy as np

from srs.adapters.orbit.skyfield_propagator import SkyfieldPropagator
from srs.domain.orbit import radar
from srs.domain.orbit.cue import cue_half_angle_deg
from srs.domain.orbit.elements import OrbitElementSet
from srs.domain.orbit.pass_finder import find_passes
from srs.domain.orbit.ports import propagator_sampler
from srs.domain.orbit.site import Fence, RadarSite, Site

TLE_DIR = Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "tle"
EPOCH = datetime(1970, 1, 1, tzinfo=UTC)
ONE_US = timedelta(microseconds=1)
US_PER_MS = 1_000
EDGE_TOL_MS = 10.0  # PHY-10 / 13 / 14: AOS, LOS, IN, OUT
TCA_TOL_MS = 50.0
ANGLE_TOL_DEG = 0.01
RANGE_TOL_KM = 0.05
DOPPLER_TOL_HZ = 20.0  # PHY-24
FORMULA_TOL_HZ = 0.01  # PHY-22

# GT_PHYSICS "Samay test site" (PHY-10, 24, 25) and the Sutra site and fence (PHY-13, 14).
ZENITH_RADAR = RadarSite(
    Site(13.0389, 77.5124, 920.0), Fence(0.0, 90.0, -180.0, 180.0, 60.0, 90.0, 0.0, None, 30.0)
)
SUTRA_RADAR = RadarSite(
    Site(26.235936, 91.951668, 112.59), Fence(0.0, 35.3, -60.0, 60.0, 10.0, 70.0, 0.0, 2000.0, 70.0)
)
CARRIER_HZ = 1_000_000_000  # PHY-22 / 24 test carrier (Q-band)
SKYFIELD = SkyfieldPropagator()

failures: list[str] = []


def us_of(text: str) -> int:
    """UTC microseconds of an ISO instant (the domain parses no text, so the script does)."""
    return (datetime.fromisoformat(text) - EPOCH) // ONE_US


def clock(t_us: int) -> str:
    return (EPOCH + timedelta(microseconds=t_us)).strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]


def orbit(name: str) -> OrbitElementSet:
    line1, line2 = (TLE_DIR / f"{name}.tle").read_text("ascii").splitlines()
    return OrbitElementSet.from_lines(line1, line2, "golden", 0)


def _direction(azimuth_deg: float, elevation_deg: float) -> np.ndarray:
    az, el = math.radians(azimuth_deg), math.radians(elevation_deg)
    return np.array([math.cos(el) * math.sin(az), math.cos(el) * math.cos(az), math.sin(el)])


def angle_deg(point: radar.Pointing, expected_az_el: tuple[float, float]) -> float:
    """Great-circle angle between a pointing and an (azimuth, elevation) pair (atan2 form)."""
    one = _direction(point.azimuth_deg, point.elevation_deg)
    two = _direction(*expected_az_el)
    return math.degrees(math.atan2(float(np.linalg.norm(np.cross(one, two))), float(one @ two)))


def check(label: str, got: float, want: float, tol: float, unit: str) -> None:
    """Print one result and record a failure when it is outside the golden tolerance."""
    ok = abs(got - want) <= tol
    print(f"  {'ok  ' if ok else 'FAIL'} {label}: {got:.6f} {unit} (golden {want} +-{tol})")
    if not ok:
        failures.append(label)


def check_time(label: str, got_us: int, golden_iso: str, tol_ms: float) -> None:
    """A pass time against its golden instant; the difference is printed in ms."""
    print(f"  {label} {clock(got_us)}Z")
    check(f"{label} error", (got_us - us_of(golden_iso)) / US_PER_MS, 0.0, tol_ms, "ms")


def passes_of(name: str, radar_site: RadarSite, start: str, end: str) -> list[tuple[int, int, int]]:
    sample = propagator_sampler(SKYFIELD, orbit(name), radar_site.site)
    found = find_passes(sample, radar_site, us_of(start), us_of(end)).passes
    return [(p.aos_us, p.tca_us, p.los_us) for p in found]


def demo_t5_pass() -> tuple[int, int, int]:
    print("PHY-10 T5 pass, 550 km overhead (zenith box el 60..90)")
    ((aos, tca, los),) = passes_of(
        "T5", ZENITH_RADAR, "2026-11-03T07:20:00Z", "2026-11-03T07:50:00Z"
    )
    check_time("AOS", aos, "2026-11-03T07:33:05.996+00:00", EDGE_TOL_MS)
    check_time("TCA", tca, "2026-11-03T07:33:46.967+00:00", TCA_TOL_MS)
    check_time("LOS", los, "2026-11-03T07:34:27.939+00:00", EDGE_TOL_MS)
    at_tca = radar.pointing_at_time(SKYFIELD, orbit("T5"), ZENITH_RADAR.site, tca)
    check("el at TCA", at_tca.elevation_deg, 89.9622, ANGLE_TOL_DEG, "deg")
    return aos, tca, los


def demo_fence() -> None:
    print("PHY-13 ISS through the Sutra fence: low-elevation entry, azimuth-edge exit")
    ((aos, _, los),) = passes_of("T4", SUTRA_RADAR, "2014-01-21T03:40:00Z", "2014-01-21T03:50:00Z")
    check_time("IN", aos, "2014-01-21T03:44:01.829+00:00", EDGE_TOL_MS)
    check_time("OUT", los, "2014-01-21T03:45:33.774+00:00", EDGE_TOL_MS)
    print("PHY-14 ISS through the Sutra fence: entry over the top edge")
    ((aos, _, los),) = passes_of("T4", SUTRA_RADAR, "2014-01-22T17:55:00Z", "2014-01-22T18:05:00Z")
    check_time("IN", aos, "2014-01-22T17:59:41.517+00:00", EDGE_TOL_MS)
    check_time("OUT", los, "2014-01-22T18:02:41.742+00:00", EDGE_TOL_MS)


def demo_radar_formulas() -> None:
    print("PHY-20 / PHY-21 echo delay and maximum unambiguous PRF at 2000 km")
    check("echo delay", radar.echo_delay_us(2_000_000), 13342.563807926, 1e-6, "us")
    print(f"  boundary form (rounded up, N5): {radar.echo_delay_whole_us(2_000_000)} us")
    check("max PRF", radar.max_prf_hz(2_000_000), 74.9481145, 1e-6, "Hz")
    print("PHY-22 two-way Doppler, 1 GHz, 7 km/s")
    check("closing", radar.doppler_two_way_hz(CARRIER_HZ, -7000.0), 46698.97, FORMULA_TOL_HZ, "Hz")
    check("opening", radar.doppler_two_way_hz(CARRIER_HZ, 7000.0), -46698.97, FORMULA_TOL_HZ, "Hz")
    print("PHY-23 cue box half-angle (k 3, sigma 1970 m, range 1000 km)")
    check("half-angle", cue_half_angle_deg(3, 1970, 1_000_000), 0.338614, 1e-6, "deg")


def demo_pass_doppler_and_pointing() -> None:
    print("PHY-24 T5 at the golden AOS, 1 GHz carrier")
    state = radar.pointing_at_time(
        SKYFIELD, orbit("T5"), ZENITH_RADAR.site, us_of("2026-11-03T07:33:05.996+00:00")
    )
    doppler = radar.doppler_two_way_hz(CARRIER_HZ, state.range_rate_mps)
    print(f"  info range rate: {state.range_rate_mps:.2f} m/s (no GT tolerance, DEC-022)")
    check("two-way Doppler", doppler, 23545.9, DOPPLER_TOL_HZ, "Hz")
    check("range", state.range_m / 1e3, 628.217, RANGE_TOL_KM, "km")
    print("PHY-25 mid-dwell pointing (look 66650 us before the TCA, dwell 133300 us)")
    tca_us = us_of("2026-11-03T07:33:46.967+00:00")
    point = radar.pointing_at(SKYFIELD, orbit("T5"), ZENITH_RADAR.site, tca_us - 66_650, 133_300)
    check("elevation", point.elevation_deg, 89.9622, ANGLE_TOL_DEG, "deg")
    # Not the raw azimuth: at el 89.96 deg it is ill-conditioned (Physics F-01); the GT criterion
    # is the angle between the two directions.
    check("angle to GT az/el", angle_deg(point, (257.39, 89.9622)), 0.0, ANGLE_TOL_DEG, "deg")


def main() -> int:
    demo_t5_pass()
    demo_fence()
    demo_radar_formulas()
    demo_pass_doppler_and_pointing()
    print(f"\n{'FAIL: ' + ', '.join(failures) if failures else 'P02 demo: every golden value ok'}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
