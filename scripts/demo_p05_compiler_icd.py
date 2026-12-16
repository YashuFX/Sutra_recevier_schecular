"""P05 demo: the look compiler and the ICD v3 codec on the golden inputs.

Run: uv run python -I scripts/demo_p05_compiler_icd.py   (exit 0 only if every golden value holds)

1. Compile the GT_CORE T2-01 `FramePack` (every look asks for the 7-beam cluster; synthetic
   `LookSpec` targets behind the propagator port) to a `FramePlan` and print per look the demand
   id -> wire look_id, task_id tag, class byte, waveform / dwell, tx az / el in mdeg, rx offsets,
   gate in metres and any DEGRADED reason; then the body sha256 (CMP-02).
2. Encode the plan, print the hex and the datagram count, fragment it (also at a small MTU),
   reassemble the fragments in reverse order, decode, and show the plan comes back equal.
3. Encode the ICD-02 FRAME_PLAN vector **through the codec only**, print the hex and the decoded
   fields. ICD-02 is not a compiler output (el 82.357 deg is outside the fence, waveform 3 does
   not hold an 885 km gate end, dwell 20 000 is not n x PRI); the ICD-01 heartbeat is rebuilt
   too. The vectors and the recorded sha256 are copied from loop_dev_plan/golden_tests (GT_ICD,
   GT_CORE CMP-02). The script cannot import from `tests`, so every input is rebuilt inline;
   it lives in `scripts/` because ruff T20 bans `print` elsewhere (RULES R3.2).
"""

from __future__ import annotations

import random
import sys
from dataclasses import dataclass, replace
from pathlib import Path

import numpy as np

from srs.core.settings import Settings
from srs.domain.compiler.compile import compile_frame
from srs.domain.compiler.plan import CompiledLook, FramePlan
from srs.domain.compiler.spec import LookSpec, TargetGeometry
from srs.domain.icd.codec import decode_datagram, encode_datagram
from srs.domain.icd.fragment import MTU_BYTES, fragment_plan, reassemble_plan
from srs.domain.icd.frame_plan import frame_plan_digest, pack_frame_plan_body
from srs.domain.icd.messages import (
    Datagram,
    FramePlanBody,
    FramePlanFragment,
    GpsHeartbeat,
    PlanLook,
    RxEntry,
)
from srs.domain.orbit.cue import CueModel
from srs.domain.orbit.elements import OrbitElementSet
from srs.domain.orbit.ports import TimesUs, TopoSamples
from srs.domain.orbit.site import Site
from srs.domain.orbit.waveform import WaveformClass, WaveformTable
from srs.domain.tier2.model import FramePack, LookClass, LookDemand, PlacedLook
from srs.domain.tier2.pack import pack_frame

# A dummy login: Settings needs one to exist, the demo never opens a connection.
SETTINGS = Settings.model_validate({"db_user": "demo", "db_password": "demo"})
TLE_PATH = Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "tle" / "T4.tle"
SKY_SITE = Site(26.235936, 91.951668, 112.59)
T0_US = 1_793_873_100_000_000  # GT_ICD T0
FRAME_US = 100_000
FRAME_K = 1_000  # the T2-01 frame
T_FRAME_US = T0_US + FRAME_K * FRAME_US
EXPERIMENT_ID = 42
PRI_US = 5_000  # the one-class table that makes the T2-01 dwells whole pulse counts
FULL_CLUSTER = 7
EXPECTED_FRAGMENTS = 3
TOP_RANGE_M = 2_000_000.0  # fence edge: the 2020 km class (DEC-023a)
TOP_WAVEFORM = 9
TOP_PULSES = 10
TOP_DWELL_US = 134_760  # 10 x PRI 13 476
SMALL_MTU = 200  # (200 - 42) // 68 = 2 looks per datagram: three fragments for five looks
PLAN_SEQ = 100
ICD_02_SEQ = 8
ICD_02_TIMESTAMP_US = T0_US - 200_000
RECORDED_CMP_02 = "c4c57ef6d74285084e047d1aab899b7045bd2a23c2d61974f3adde6440722de2"
ICD_01_HEX = "a55a03100000000700065f84a0e5cb00000d00065f84a0e5cb0001ffffff069f311bb2"
ICD_02_HEX = (
    "a55a03110000000800065f84a0e2bdc000400000002a0000000000065f84a0e5cb0001000001000003e90000004d"
    "0100030100065f84a0e5cb0000004e2000018f7a000141b5000ce4c8000d810800000000971bc05b"
)
T2_TABLE = WaveformTable(
    (WaveformClass(1, 740_000.0, PRI_US, 0, 0),), gate_half_length_m=20_000.0, max_duty=0.10
)

failures: list[str] = []


def check(label: str, ok: bool) -> None:
    print(f"  {'ok  ' if ok else 'FAIL'} {label}")
    if not ok:
        failures.append(label)


@dataclass(frozen=True)
class DemoSky:
    """A straight-line az / el / range target behind the propagator port (no SGP4)."""

    az_deg: float
    el_deg: float
    range_m: float
    rate_mps: float = -3_000.0  # range rate, negative = closing

    def sample(self, orbit: OrbitElementSet, site: Site, times_us: TimesUs) -> TopoSamples:
        seconds = (times_us - T_FRAME_US) / 1_000_000.0
        az = np.radians(self.az_deg + 0.4 * seconds)
        el = np.radians(self.el_deg - 0.1 * seconds)
        enu = np.stack([np.cos(el) * np.sin(az), np.cos(el) * np.cos(az), np.sin(el)], axis=1)
        return TopoSamples(
            t_us=times_us,
            enu=enu,
            range_m=self.range_m + self.rate_mps * seconds,
            range_rate_mps=np.full(times_us.shape, self.rate_mps),
        )


def t2_01_demands() -> list[LookDemand]:
    """GT_CORE T2-01: F1 confirm, T1 / T3 / T2 track, C1 cued, S1 / S2 search; ids 1..7."""
    rows = [
        (LookClass.CONFIRM, 10_000, FRAME_K + 2),
        (LookClass.TRACK, 20_000, FRAME_K + 2),
        (LookClass.TRACK, 20_000, FRAME_K + 3),
        (LookClass.TRACK, 20_000, FRAME_K + 4),
        (LookClass.CUED, 25_000, FRAME_K + 2),
        (LookClass.SEARCH, 20_000, None),
        (LookClass.SEARCH, 20_000, None),
    ]
    return [
        LookDemand(n, n, cls, dwell, due, FULL_CLUSTER)
        for n, (cls, dwell, due) in enumerate(rows, start=1)
    ]


def cue_model(sigma_m: float) -> CueModel:
    """k 3, a constant one-sigma along-track error (no growth with TLE age)."""
    return CueModel(3.0, sigma_m, 0.0)


def compile_t2_01(demands: list[LookDemand]) -> FramePlan:
    line1, line2 = TLE_PATH.read_text("ascii").splitlines()
    orbit = OrbitElementSet.from_lines(line1, line2, "golden", 0)
    pack = pack_frame(FRAME_K, demands, 0, SETTINGS.tier2_config())
    specs = {}
    for look in pack.placed:
        sky = DemoSky(
            10.0 + 7.0 * look.look_id,
            28.0 + 4.0 * look.look_id,
            600_000.0 + 15_000.0 * look.look_id,
        )
        specs[look.look_id] = LookSpec(
            TargetGeometry(sky, orbit, SKY_SITE), 1, look.dwell_us // PRI_US
        )
    # The T4 element set is from 2014: a flat 1 km one-sigma stands in for a fresh TLE.
    cfg = replace(SETTINGS.compiler_config(), waveforms=T2_TABLE, cue_model=cue_model(1_000.0))
    return compile_frame(EXPERIMENT_ID, FRAME_K, T_FRAME_US, pack, specs, cfg)


def show_look(entry: CompiledLook) -> None:
    wire = entry.wire
    rx = " ".join(f"({r.az_off_mdeg},{r.el_off_mdeg})" for r in wire.rx)
    flag = entry.cue.explanation or "none"
    print(
        f"  demand {entry.demand_id} -> look_id {wire.look_id}  task {wire.task_id}  "
        f"class {wire.class_id}  wf {wire.waveform_id} dwell {wire.dwell_us}  "
        f"tx az/el {wire.tx_az_mdeg}/{wire.tx_el_mdeg} mdeg  gate {wire.gate_start_m}-"
        f"{wire.gate_end_m} m  DEGRADED {flag}"
    )
    print(f"      rx[{wire.n_rx}] {rx}")


def datagrams_of(body: FramePlanBody, mtu: int, first_seq: int) -> list[bytes]:
    return [
        encode_datagram(Datagram(first_seq + i, T_FRAME_US - 200_000, fragment))
        for i, fragment in enumerate(fragment_plan(body, mtu))
    ]


def fragment_of(raw: bytes) -> FramePlanFragment:
    message = decode_datagram(raw).message
    if not isinstance(message, FramePlanFragment):
        raise TypeError(f"expected a FRAME_PLAN, decoded {type(message).__name__}")
    return message


def reassembled(raws: list[bytes]) -> FramePlanBody:
    """Decode the datagrams in reverse arrival order and put the plan back together."""
    return reassemble_plan([fragment_of(raw) for raw in reversed(raws)])


def demo_compile() -> FramePlan:
    print("1. T2-01 pack -> FramePlan (frame", FRAME_K, ", experiment", EXPERIMENT_ID, ")")
    plan = compile_t2_01(t2_01_demands())
    for entry in plan.looks:
        show_look(entry)
    print(f"  body sha256 {plan.sha256}")
    check("CMP-02 body sha256 is the recorded value", plan.sha256 == RECORDED_CMP_02)
    digests = set()
    for seed in (1, 2, 3):
        demands = t2_01_demands()
        random.Random(seed).shuffle(demands)  # noqa: S311 -- seeded shuffle, not security
        digests.add(compile_t2_01(demands).sha256)
    check("three shuffled input orders give the same sha256", digests == {plan.sha256})
    check(
        "five looks, order 0..4, look_id = frame * 256 + order",
        [look.look_id - FRAME_K * 256 for look in plan.body.looks] == [0, 1, 2, 3, 4],
    )
    check(
        "the digest is the sha256 of the unfragmented body",
        frame_plan_digest(plan.body) == plan.sha256,
    )
    return plan


def demo_gate_too_short() -> None:
    """One top-class look closing at 7 km/s: the range walk moves the sigma limit to 6 509 m."""
    print("1b. DEGRADED GATE_TOO_SHORT (2000 km, 134 760 us, 7 km/s closing, h 20 km, k 3)")
    orbit_line1, orbit_line2 = TLE_PATH.read_text("ascii").splitlines()
    orbit = OrbitElementSet.from_lines(orbit_line1, orbit_line2, "golden", 0)
    sky = DemoSky(30.0, 45.0, TOP_RANGE_M)
    sky = replace(sky, rate_mps=-7_000.0)
    flags = {}
    for sigma_m in (6_500.0, 6_520.0):
        cfg = replace(SETTINGS.compiler_config(), cue_model=cue_model(sigma_m))
        spec = LookSpec(TargetGeometry(sky, orbit, SKY_SITE), TOP_WAVEFORM, TOP_PULSES)
        placed = PlacedLook(1, 1, LookClass.TRACK, 0, TOP_DWELL_US, 1)
        pack = FramePack(FRAME_K, 0, (placed,), (), 0)
        plan = compile_frame(EXPERIMENT_ID, FRAME_K, T_FRAME_US, pack, {1: spec}, cfg)
        flags[sigma_m] = plan.looks[0].cue.explanation or "none"
        print(f"  sigma {sigma_m:.0f} m: DEGRADED {flags[sigma_m]}")
    check("sigma 6 500 m is not degraded", flags[6_500.0] == "none")
    check("sigma 6 520 m is GATE_TOO_SHORT", flags[6_520.0] == "GATE_TOO_SHORT")


def demo_wire(plan: FramePlan) -> None:
    print("2. encode, fragment, reassemble, decode")
    body_bytes = pack_frame_plan_body(plan.body)
    whole = datagrams_of(plan.body, MTU_BYTES, PLAN_SEQ)
    print(f"  body {len(body_bytes)} B; MTU {MTU_BYTES}: {len(whole)} datagram, {len(whole[0])} B")
    print(f"  hex {whole[0].hex()}")
    check("one datagram of 22 + 20 + 5 x 68 = 382 B", [len(raw) for raw in whole] == [382])
    check("decode(encode(plan)) equals the plan", reassembled(whole) == plan.body)
    pieces = datagrams_of(plan.body, SMALL_MTU, PLAN_SEQ)
    print(f"  at MTU {SMALL_MTU}: {len(pieces)} datagrams of {[len(raw) for raw in pieces]} B")
    check(
        "three fragments, each within the MTU",
        len(pieces) == EXPECTED_FRAGMENTS and max(map(len, pieces)) <= SMALL_MTU,
    )
    again = reassembled(pieces)
    check("fragments reassembled in reverse order equal the plan", again == plan.body)
    check("re-fragmenting gives the same digest", frame_plan_digest(again) == plan.sha256)


def icd_02_body() -> FramePlanBody:
    look = PlanLook(
        look_id=1001,
        task_id=77,
        class_id=1,
        waveform_id=3,
        t_start_us=T0_US,
        dwell_us=20_000,
        tx_az_mdeg=102_266,
        tx_el_mdeg=82_357,
        gate_start_m=845_000,
        gate_end_m=885_000,
        rx=(RxEntry(0, 0),),
    )
    return FramePlanBody(EXPERIMENT_ID, 0, T0_US, (look,), 0)


def demo_codec_vectors() -> None:
    print("3. ICD-02 through the codec only (not a compiler output), and ICD-01")
    raw = encode_datagram(
        Datagram(ICD_02_SEQ, ICD_02_TIMESTAMP_US, FramePlanFragment(icd_02_body()))
    )
    print(f"  ICD-02 {len(raw)} B: {raw.hex()}")
    check("ICD-02 hex is the golden vector", raw.hex() == ICD_02_HEX)
    decoded = decode_datagram(raw)
    message = fragment_of(raw)
    look = message.body.looks[0]
    print(
        f"  decoded seq {decoded.seq}, experiment {message.body.experiment_id}, "
        f"look {look.look_id}, task {look.task_id}, class {look.class_id}, wf {look.waveform_id}, "
        f"az/el {look.tx_az_mdeg}/{look.tx_el_mdeg}, gate {look.gate_start_m}-{look.gate_end_m}, "
        f"rx {look.rx}"
    )
    check(
        "ICD-02 decodes back to the inputs",
        message.body == icd_02_body() and decoded.seq == ICD_02_SEQ,
    )
    beat = Datagram(7, T0_US, GpsHeartbeat(gps_utc_us=T0_US, pps_locked=1, offset_ns=-250))
    check("ICD-01 heartbeat hex is the golden vector", encode_datagram(beat).hex() == ICD_01_HEX)


def main() -> int:
    plan = demo_compile()
    demo_gate_too_short()
    demo_wire(plan)
    demo_codec_vectors()
    print(f"\n{'FAIL: ' + ', '.join(failures) if failures else 'P05 demo: every golden value ok'}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
