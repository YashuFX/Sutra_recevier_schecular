"""Tier 1 candidates from pass windows (P03 T5): ids, need / end, clipped passes, dwell (N6)."""

from __future__ import annotations

import hashlib

import pytest
from tests.fixtures.orbits import orbit_of
from tests.fixtures.passes import SUTRA_RADAR, search
from tests.fixtures.timetext import iso_to_us
from tests.fixtures.waveforms import DEFAULT_TABLE
from tests.golden.tier1_fixture import GT_CONFIG, NOW_US

from srs.domain.errors import InvariantError
from srs.domain.orbit.errors import RangeBeyondTable
from srs.domain.orbit.pass_finder import PassSearch, PassWindow, RejectedPass, RejectionReason
from srs.domain.orbit.waveform import dwell_us, look_waveform
from srs.domain.tier1.candidates import (
    CandidatePolicy,
    table_dwell_us,
    task_id_of,
    tasks_from_passes,
)
from srs.domain.tier1.config import Priority
from srs.domain.tier1.cycle import CycleInput, plan_cycle
from srs.domain.time.units import US_PER_SECOND

POLICY = CandidatePolicy(Priority.NORMAL, 1_000_000, 10, DEFAULT_TABLE)
NORAD = 25544


def window(
    aos_us: int,
    los_us: int,
    aos_range_m: float = 1_000_000.0,
    los_range_m: float = 1_500_000.0,
    starts: bool = False,
    ends: bool = False,
) -> PassWindow:
    mid = (aos_us + los_us) // 2
    return PassWindow(aos_us, mid, los_us, 1.0, aos_range_m, los_range_m, starts, ends)


def test_task_id_is_the_first_63_bits_of_the_sha256_and_deterministic() -> None:
    digest = hashlib.sha256(b"25544:1793873160000000").digest()
    assert task_id_of(NORAD, 1_793_873_160_000_000) == int.from_bytes(digest[:8], "big") >> 1
    assert task_id_of(NORAD, 1_793_873_160_000_000) == task_id_of(NORAD, 1_793_873_160_000_000)
    assert 0 < task_id_of(NORAD, 1) < 2**63
    assert task_id_of(NORAD, 1) != task_id_of(NORAD, 2)
    assert task_id_of(NORAD, 1) != task_id_of(NORAD + 1, 1)


def test_one_task_per_accepted_pass_need_aos_end_los_and_rejected_passes_are_not_tasks() -> None:
    aos, los = NOW_US + 300 * US_PER_SECOND, NOW_US + 420 * US_PER_SECOND
    short = window(NOW_US + 900 * US_PER_SECOND, NOW_US + 905 * US_PER_SECOND)
    found = PassSearch((window(aos, los),), (RejectedPass(short, RejectionReason.SHORT_PASS),))
    (task,) = tasks_from_passes(NORAD, found, NOW_US, POLICY, GT_CONFIG)
    assert (task.need_us, task.end_us, task.revisit_us) == (aos, los, 1_000_000)
    assert task.task_id == task_id_of(NORAD, aos)


def test_deadline_urgency_comes_from_aos_minus_now() -> None:
    near = tasks_from_passes(
        NORAD,
        PassSearch((window(NOW_US + 60 * US_PER_SECOND, NOW_US + 200 * US_PER_SECOND),), ()),
        NOW_US,
        POLICY,
        GT_CONFIG,
    )[0]
    far = tasks_from_passes(
        NORAD,
        PassSearch((window(NOW_US + 540 * US_PER_SECOND, NOW_US + 700 * US_PER_SECOND),), ()),
        NOW_US,
        POLICY,
        GT_CONFIG,
    )[0]
    # priority NORMAL 0.5, mission 0.5 (default), revisit 0 (never seen): S = 0.2 + 0.35 d + 0.075
    assert near.score == pytest.approx(0.4 * 0.5 + 0.35 * 0.9 + 0.15 * 0.5)
    assert far.score == pytest.approx(0.4 * 0.5 + 0.35 * 0.1 + 0.15 * 0.5)
    assert near.score > far.score


def test_a_pass_in_view_at_now_is_due_at_once() -> None:
    inview = window(NOW_US - 10 * US_PER_SECOND, NOW_US + 50 * US_PER_SECOND, starts=True)
    (task,) = tasks_from_passes(NORAD, PassSearch((inview,), ()), NOW_US, POLICY, GT_CONFIG)
    assert task.need_us == NOW_US
    result = plan_cycle(CycleInput(GT_CONFIG, (task,)), NOW_US)
    assert result.admitted == (task,)


def test_a_clipped_start_after_the_los_is_capped_at_the_end() -> None:
    gone = window(NOW_US - 60 * US_PER_SECOND, NOW_US - 10 * US_PER_SECOND, starts=True)
    (task,) = tasks_from_passes(NORAD, PassSearch((gone,), ()), NOW_US, POLICY, GT_CONFIG)
    assert task.need_us == task.end_us == NOW_US - 10 * US_PER_SECOND
    assert plan_cycle(CycleInput(GT_CONFIG, (task,)), NOW_US).expired == (task,)


def test_a_pass_still_in_view_at_the_window_end_keeps_the_window_end_as_its_end() -> None:
    end = NOW_US + 1800 * US_PER_SECOND
    open_ended = window(NOW_US + 30 * US_PER_SECOND, end, ends=True)
    (task,) = tasks_from_passes(NORAD, PassSearch((open_ended,), ()), NOW_US, POLICY, GT_CONFIG)
    assert task.end_us == end
    result = plan_cycle(CycleInput(GT_CONFIG, (task,)), NOW_US)
    assert result.admitted == (task,)  # holds its budget; the next cycle re-searches


def test_default_dwell_is_the_table_dwell_at_r_max_plus_the_gate_d6() -> None:
    far_edge = window(NOW_US, NOW_US + 100 * US_PER_SECOND, 1_489_045.0, 900_481.0)
    (task,) = tasks_from_passes(NORAD, PassSearch((far_edge,), ()), NOW_US, POLICY, GT_CONFIG)
    # 1489.045 km + the 20 km gate = 1509.045 km: past the 1500 km limit, so the 1750 km class
    # (PRI ceil(2 x 1750 km / c) = 11675 us), never a 1500 km class (N-B2).
    assert task.dwell_us == 10 * 11_675
    nearer = window(NOW_US, NOW_US + 100 * US_PER_SECOND, 900_481.0, 440_929.0)
    (small,) = tasks_from_passes(NORAD, PassSearch((nearer,), ()), NOW_US, POLICY, GT_CONFIG)
    assert small.dwell_us == 10 * 6_672  # 920.481 km: the 1000 km class
    assert small.dwell_us < task.dwell_us
    fence_edge = window(NOW_US, NOW_US + 100 * US_PER_SECOND, 2_000_000.0, 1_000_000.0)
    (top,) = tasks_from_passes(NORAD, PassSearch((fence_edge,), ()), NOW_US, POLICY, GT_CONFIG)
    assert top.dwell_us == 10 * 13_476  # 2000 km + 20 km: the top class reaches the gate


@pytest.mark.parametrize(
    ("r_km", "expected_dwell_us"),
    [(500.0, 50_040), (1000.0, 83_400), (1489.045, 116_750), (2000.0, 134_760)],
)
def test_tier_1_charge_equals_the_tier_2_look_dwell_from_the_one_function_n_b4(
    r_km: float, expected_dwell_us: int
) -> None:
    """N-B4: a pass whose farthest point is R, charged by Tier 1, and a look at the same range."""
    edge = window(NOW_US, NOW_US + 100 * US_PER_SECOND, r_km * 1000.0, 400_000.0)
    (task,) = tasks_from_passes(NORAD, PassSearch((edge,), ()), NOW_US, POLICY, GT_CONFIG)
    waveform_id, look_dwell = look_waveform(r_km * 1000.0, 400_000.0, 10, DEFAULT_TABLE)
    assert task.dwell_us == look_dwell == expected_dwell_us
    assert (
        look_dwell
        == dwell_us(waveform_id, 10, DEFAULT_TABLE)
        == table_dwell_us(edge, 10, DEFAULT_TABLE)
    )


def test_a_pass_beyond_the_top_class_is_refused_with_a_typed_error() -> None:
    beyond = window(NOW_US, NOW_US + 100 * US_PER_SECOND, 2_030_000.0, 1_000_000.0)
    with pytest.raises(RangeBeyondTable):
        tasks_from_passes(NORAD, PassSearch((beyond,), ()), NOW_US, POLICY, GT_CONFIG)


def test_a_given_dwell_below_the_table_dwell_is_refused_and_a_longer_one_is_kept() -> None:
    far = window(NOW_US, NOW_US + 100 * US_PER_SECOND, 2_000_000.0, 1_000_000.0)
    one = PassSearch((far,), ())
    short = CandidatePolicy(Priority.NORMAL, 1_000_000, 10, DEFAULT_TABLE, dwell_us=133_300)
    with pytest.raises(InvariantError, match="DEC-023"):  # the T1-04 input is below 134 760
        tasks_from_passes(NORAD, one, NOW_US, short, GT_CONFIG)
    longer = CandidatePolicy(Priority.NORMAL, 1_000_000, 10, DEFAULT_TABLE, dwell_us=140_000)
    assert tasks_from_passes(NORAD, one, NOW_US, longer, GT_CONFIG)[0].dwell_us == 140_000


@pytest.mark.parametrize(
    "kwargs", [{"revisit_us": 0}, {"n_pulses": 0}, {"dwell_us": 0}, {"dwell_us": -1}]
)
def test_policy_refuses_non_positive_values(kwargs: dict[str, int]) -> None:
    base = {"priority": Priority.NORMAL, "revisit_us": 1, "n_pulses": 1, "waveforms": DEFAULT_TABLE}
    with pytest.raises(InvariantError):
        CandidatePolicy(**{**base, **kwargs})  # type: ignore[arg-type]  # keyword dict of ints


def test_a_given_dwell_above_the_revisit_is_a_config_error_d9() -> None:
    with pytest.raises(InvariantError, match="revisit_us"):
        CandidatePolicy(
            Priority.NORMAL,
            revisit_us=100_000,
            n_pulses=10,
            waveforms=DEFAULT_TABLE,
            dwell_us=133_430,
        )
    kept = CandidatePolicy(
        Priority.NORMAL, revisit_us=133_430, n_pulses=10, waveforms=DEFAULT_TABLE, dwell_us=133_430
    )
    assert kept.dwell_us == kept.revisit_us


def test_a_last_seen_object_gets_a_revisit_urgency_term() -> None:
    seen = CandidatePolicy(
        Priority.NORMAL, 1_000_000, 10, DEFAULT_TABLE, last_seen_us=NOW_US - 500_000
    )
    one = PassSearch((window(NOW_US + 60 * US_PER_SECOND, NOW_US + 200 * US_PER_SECOND),), ())
    fresh = tasks_from_passes(NORAD, one, NOW_US, POLICY, GT_CONFIG)[0]
    stale = tasks_from_passes(NORAD, one, NOW_US, seen, GT_CONFIG)[0]
    assert stale.score == pytest.approx(fresh.score + 0.10 * 0.5)


def test_real_iss_pass_through_the_sutra_fence_becomes_one_admitted_task() -> None:
    """PHY-13 pass (2014-01-21 03:44:01.829 to 03:45:33.774) from the real propagator chain."""
    now = iso_to_us("2014-01-21T03:40:00Z")
    found = search(orbit_of("T4"), "2014-01-21T03:40:00Z", "2014-01-21T04:10:00Z", SUTRA_RADAR)
    (task,) = tasks_from_passes(NORAD, found, now, POLICY, GT_CONFIG)
    assert abs(task.need_us - iso_to_us("2014-01-21T03:44:01.829Z")) <= 10_000
    assert abs(task.end_us - iso_to_us("2014-01-21T03:45:33.774Z")) <= 10_000
    assert (
        task.dwell_us == 10 * 11_675
    )  # R_max 1489.045 km (PHY-13 entry) + 20 km gate: 1750 km class
    result = plan_cycle(CycleInput(GT_CONFIG, (task,)), now)
    assert [w.reason.value for w in result.waiting] == ["NOT_DUE"]  # AOS is 241 s away
    later = plan_cycle(CycleInput(GT_CONFIG, (task,)), now + 200 * US_PER_SECOND)
    assert later.admitted == (task,)
