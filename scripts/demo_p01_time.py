"""P01 demo: global time and the experiment kernel, checked against the golden values.

Run: uv run python -I scripts/demo_p01_time.py     (exit 0 only if every value equals the golden)

It only calls `srs.domain.time` and `srs.domain.experiment`. The expected values are copied from
loop_dev_plan/golden_tests/GT_CORE.md (C-02 a-f, C-03, C-04, C-06, C-07); this script lives in
`scripts/` because ruff T20 bans `print` elsewhere (RULES R3.2). `-I` drops the working directory
from sys.path, so the golden fixture under tests/ is not importable and its values are repeated.
"""

from __future__ import annotations

import sys

from srs.domain.experiment.control import pause, resume, stop
from srs.domain.time.errors import T0Invalid, T0Reason
from srs.domain.time.grid import FrameGrid
from srs.domain.time.t0 import T0Mode, choose_t0
from srs.domain.time.units import US_PER_SECOND

T0_US = 1_793_873_100_000_000  # 2026-11-05T10:05:00Z
FRAME_US = 100_000
LEAD_FRAMES = 2
ARM_LEAD_US = 500_000

# (clock time UTC, t_us, frame k, MET us): GT_CORE common fixture, C-01 / C-03.
FIXTURE = (
    ("10:04:00.800", 1_793_873_040_800_000, -592, -59_200_000),
    ("10:04:59.700", 1_793_873_099_700_000, -3, -300_000),
    ("10:04:59.800", 1_793_873_099_800_000, -2, -200_000),
    ("10:06:00.050", 1_793_873_160_050_000, 600, 60_050_000),
    ("10:06:30.020", 1_793_873_190_020_000, 900, 90_020_000),
    ("10:06:30.300", 1_793_873_190_300_000, 903, 90_300_000),
    ("10:06:59.950", 1_793_873_219_950_000, 1199, 119_950_000),
    ("10:07:00.000", 1_793_873_220_000_000, 1200, 120_000_000),
)
NOW_1004_00_800 = 1_793_873_040_800_000
NOW_1004_00_833 = 1_793_873_040_833_000
NOW_1004_59_700 = 1_793_873_099_700_000

failures: list[str] = []


def check(label: str, got: object, want: object) -> None:
    """Print one result and record a failure when it differs from the golden value."""
    status = "ok  " if got == want else "FAIL"
    print(f"  {status} {label}: {got}" + ("" if got == want else f"   (golden {want})"))
    if got != want:
        failures.append(label)


def demo_t0() -> None:
    print("C-02 T0 selection (frame_us 100000, arm_lead_us 500000)")
    cases = (
        ("a NOW @10:04:00.800", T0Mode.NOW, NOW_1004_00_800, None, 1_793_873_041_300_000),
        ("b NEXT_MINUTE @10:04:00.800", T0Mode.NEXT_MINUTE, NOW_1004_00_800, None, T0_US),
        (
            "c NEXT_MINUTE @10:04:59.700",
            T0Mode.NEXT_MINUTE,
            NOW_1004_59_700,
            None,
            1_793_873_160_000_000,
        ),
        ("d NOW @10:04:00.833", T0Mode.NOW, NOW_1004_00_833, None, 1_793_873_041_400_000),
    )
    for label, mode, now_us, requested, want in cases:
        check(label, choose_t0(mode, now_us, ARM_LEAD_US, FRAME_US, requested), want)
    refusals = (
        ("e UTC 10:05:00.050", T0_US + 50_000, T0Reason.NOT_ON_GRID),
        ("f UTC 10:04:01.000", 1_793_873_041_000_000, T0Reason.TOO_SOON),
    )
    for label, requested_us, reason in refusals:
        try:
            choose_t0(T0Mode.UTC, NOW_1004_00_800, ARM_LEAD_US, FRAME_US, requested_us)
        except T0Invalid as refused:
            check(f"{label} refused with", refused.reason, reason)
            print(f"       {refused}")
        else:
            check(f"{label} refused with", "accepted", reason)


def demo_frames(grid: FrameGrid) -> None:
    print(f"C-01 / C-03 frame and MET, T0 = {grid.t0_us}")
    for label, t_us, frame_k, met_us in FIXTURE:
        check(f"{label} frame", grid.frame_of(t_us), frame_k)
        check(f"{label} MET us", grid.met_us(t_us), met_us)
        check(f"{label} start_of(frame)", grid.start_of(frame_k), T0_US + frame_k * FRAME_US)
    print("C-04 send time")
    check("frame 0, lead 2", grid.send_time_us(0, 2), 1_793_873_099_800_000)
    check("frame 0, lead 3", grid.send_time_us(0, 3), 1_793_873_099_700_000)
    check("frame 600, lead 2", grid.send_time_us(600, 2), 1_793_873_159_800_000)


def demo_control(grid: FrameGrid) -> None:
    print("C-06 pause at 10:06:00.050, resume at 10:06:30.020")
    paused = pause(grid, LEAD_FRAMES, FIXTURE[3][1])
    check("committed frames", tuple(range(600, paused.first_empty_frame)), (600, 601, 602))
    check("first empty frame", paused.first_empty_frame, 603)
    resumed = resume(grid, LEAD_FRAMES, FIXTURE[4][1])
    check("next tick", resumed.next_tick_frame, 901)
    check("tick plans frame", resumed.planned_frame, 903)
    check("frame 903 executes at us", resumed.planned_start_us, 1_793_873_190_300_000)
    check("T0 after pause / resume", (paused.t0_us, resumed.t0_us), (T0_US, T0_US))
    print("C-07 stop at 10:07:00.000, requested 10:06:59.950")
    stopped = stop(grid, LEAD_FRAMES, FIXTURE[7][1], FIXTURE[6][1])
    check("LOOK_CANCEL frames", stopped.cancel_frames, (1200, 1201))
    check("first stopped frame", stopped.first_stopped_frame, 1200)
    check("MET frozen us", stopped.met_frozen_us, 120_000_000)
    check("T0 after stop", (stopped.t0_us, grid.t0_us), (T0_US, T0_US))


def main() -> int:
    grid = FrameGrid(t0_us=T0_US, frame_us=FRAME_US)
    secs = T0_US // US_PER_SECOND
    print(f"P01 time demo: T0 = {T0_US} us ({secs} s since epoch), frame {FRAME_US} us")
    demo_t0()
    demo_frames(grid)
    demo_control(grid)
    if failures:
        print(f"DEMO FAILED: {len(failures)} value(s) differ: {failures}")
        return 1
    print("DEMO OK: every value equals the golden value")
    return 0


if __name__ == "__main__":
    sys.exit(main())
