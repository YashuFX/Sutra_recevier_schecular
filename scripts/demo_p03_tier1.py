"""P03 demo: the Tier 1 planner on the golden scenarios and on one real pass.

Run: uv run python -I scripts/demo_p03_tier1.py     (exit 0 only if every golden value holds)

Part 1 runs the T1-03 (beam budget), T1-04 (transmit budget) and T1-05 (admission lead) scenarios
through `plan_cycle` and asserts the GT_CORE values. T1-03 and T1-04 test the budget logic with
given dwells: T1-03 (2000 us dwell, 100 ms revisit) is not a realistic track, and 133300 us is a
given input, not a dwell derived from range (DEC-023). Part 2 is the end-to-end line: the ISS
element set of GT_PHYSICS (T4) through the configured site and fence (`Settings.radar_site()`),
`find_passes`, `tasks_from_passes` (dwell from the waveform table at R_max + the gate, P04 D6)
and `plan_cycle`.
The expected values are copied from loop_dev_plan/golden_tests/GT_CORE.md and GT_PHYSICS.md; the
script lives in `scripts/` because ruff T20 bans `print` elsewhere (RULES R3.2). `-I` keeps the
working directory off sys.path, so the TLE text is read from tests/fixtures/tle next to this script.
"""

from __future__ import annotations

import sys
from datetime import UTC, datetime, timedelta
from fractions import Fraction
from pathlib import Path

from srs.adapters.orbit.skyfield_propagator import SkyfieldPropagator
from srs.core.settings import Settings
from srs.domain.orbit.elements import OrbitElementSet
from srs.domain.orbit.pass_finder import find_passes
from srs.domain.orbit.ports import propagator_sampler
from srs.domain.tier1.candidates import tasks_from_passes
from srs.domain.tier1.cycle import CycleInput, plan_cycle
from srs.domain.tier1.result import Tier1Result, result_sha256
from srs.domain.tier1.task import Tier1Task, WaitReason
from srs.domain.time.units import US_PER_SECOND

TLE_DIR = Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "tle"
EPOCH = datetime(1970, 1, 1, tzinfo=UTC)
ONE_US = timedelta(microseconds=1)
NORAD_ISS = 25544
GT_BEAMS = 140  # T1-03: 20 admitted x 7
# A dummy login: Settings needs one to exist, the demo never opens a connection.
SETTINGS = Settings.model_validate({"db_user": "demo", "db_password": "demo"})
CONFIG = SETTINGS.tier1_config()
NOW_US = 1_793_873_100_000_000  # GT C-fixture T0, used as "now" in the golden scenarios

failures: list[str] = []


def us_of(text: str) -> int:
    return (datetime.fromisoformat(text) - EPOCH) // ONE_US


def clock(t_us: int) -> str:
    return (EPOCH + timedelta(microseconds=t_us)).strftime("%H:%M:%S.%f")[:-3]


def check(label: str, ok: bool) -> None:
    print(f"  {'ok  ' if ok else 'FAIL'} {label}")
    if not ok:
        failures.append(label)


def task(task_id: int, dwell_us: int, revisit_us: int, score: float, offset_s: int) -> Tier1Task:
    need = NOW_US + offset_s * US_PER_SECOND
    return Tier1Task(task_id, score, need, need + 60 * US_PER_SECOND, dwell_us, revisit_us)


def show(result: Tier1Result) -> None:
    print(f"  admitted {[t.task_id for t in result.admitted]}")
    print(f"  waiting  {[(w.task.task_id, w.reason.value) for w in result.waiting]}")
    beams = result.usage_after.rx_beams(CONFIG.budget)
    print(f"  beams {beams}, occupancy {float(result.usage_after.occupancy):.4f}")


def demo_t1_03() -> None:
    print("T1-03 beam budget: 21 tasks, dwell 2000 us / revisit 100000 us (a budget test)")
    result = plan_cycle(
        CycleInput(CONFIG, tuple(task(n, 2_000, 100_000, 0.5, 0) for n in range(1, 22))), NOW_US
    )
    show(result)
    check("ids 1-20 admitted", [t.task_id for t in result.admitted] == list(range(1, 21)))
    check(
        "id 21 waits BEAM_LIMIT",
        [(w.task.task_id, w.reason) for w in result.waiting] == [(21, WaitReason.BEAM_LIMIT)],
    )
    check(
        "140 beams, occupancy 2/5",
        result.usage_after.rx_beams(CONFIG.budget) == GT_BEAMS
        and result.usage_after.occupancy == Fraction(2, 5),
    )


def demo_t1_04() -> None:
    print("T1-04 transmit budget: 6 tasks, dwell 133300 us / revisit 1 s (a given dwell, DEC-023)")
    result = plan_cycle(
        CycleInput(CONFIG, tuple(task(n, 133_300, 1_000_000, 0.5, 0) for n in range(1, 7))), NOW_US
    )
    show(result)
    check(
        "ids 1-5 admitted, sum 6665/10000",
        [t.task_id for t in result.admitted] == [1, 2, 3, 4, 5]
        and result.usage_after.occupancy == Fraction(6665, 10_000),
    )
    check(
        "id 6 waits TX_BUDGET (0.7998 > 0.70)",
        [(w.task.task_id, w.reason) for w in result.waiting] == [(6, WaitReason.TX_BUDGET)],
    )


def demo_t1_05() -> None:
    print("T1-05 admission lead 60 s, horizon 600 s: needed at +30 s, +59 s, +61 s, +700 s")
    tasks = (
        task(1, 2_000, 100_000, 0.5, 30),
        task(2, 2_000, 100_000, 0.9, 59),
        task(3, 2_000, 100_000, 0.99, 61),
        task(4, 2_000, 100_000, 1.0, 700),
    )
    result = plan_cycle(CycleInput(CONFIG, tasks), NOW_US)
    show(result)
    print(f"  beyond the horizon {list(result.beyond_horizon)}")
    check("admitted in score order [0.9, 0.5]", [t.score for t in result.admitted] == [0.9, 0.5])
    check(
        "+61 s is NOT_DUE",
        [(w.task.task_id, w.reason) for w in result.waiting] == [(3, WaitReason.NOT_DUE)],
    )
    check("+700 s is not a candidate", result.beyond_horizon == (4,))
    print(f"  result sha256 {result_sha256(result)[:16]}")


def end_to_end(now: str, label: str) -> Tier1Result:
    print(f"End to end: ISS through the configured fence, now {now} ({label})")
    line1, line2 = (TLE_DIR / "T4.tle").read_text("ascii").splitlines()
    orbit = OrbitElementSet.from_lines(line1, line2, "golden", 0)
    radar = SETTINGS.radar_site()
    now_us = us_of(now)
    end_us = now_us + (CONFIG.horizon_s + CONFIG.max_pass_s) * US_PER_SECOND
    sample = propagator_sampler(SkyfieldPropagator(), orbit, radar.site)
    search = find_passes(sample, radar, now_us, end_us)
    tasks = tasks_from_passes(NORAD_ISS, search, now_us, SETTINGS.candidate_policy(), CONFIG)
    result = plan_cycle(CycleInput(CONFIG, tasks), now_us)
    for window, candidate in zip(search.passes, tasks, strict=True):
        print(
            f"  pass AOS {clock(window.aos_us)} LOS {clock(window.los_us)} "
            f"R_max {window.max_range_m / 1e3:.1f} km starts_in_view {window.starts_in_view} "
            f"ends_in_view {window.ends_in_view}"
        )
        print(
            f"  task {candidate.task_id} score {candidate.score:.4f} dwell {candidate.dwell_us} us"
        )
    show(result)
    check("one pass, one task", len(tasks) == 1)
    return result


def main() -> int:
    demo_t1_03()
    demo_t1_04()
    demo_t1_05()
    ahead = end_to_end("2014-01-21T03:40:00+00:00", "AOS 241 s ahead")
    in_view = end_to_end("2014-01-21T03:44:30+00:00", "already in view")
    check("ahead: waits NOT_DUE", [w.reason for w in ahead.waiting] == [WaitReason.NOT_DUE])
    check("in view: admitted at once", len(in_view.admitted) == 1)
    print(f"\n{'FAIL: ' + ', '.join(failures) if failures else 'P03 demo: every golden value ok'}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
