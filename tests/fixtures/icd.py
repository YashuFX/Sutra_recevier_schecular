"""ICD v3 test vectors and builders shared by the unit tests and the ICD golden tests.

The hex vectors are copied exactly from `loop_dev_plan/golden_tests/GT_ICD.md` (ICD-01, ICD-02);
never edit them. `plan_of` builds the ICD-03 plans (codec vectors, not compiler output).
"""

from __future__ import annotations

from srs.domain.icd.messages import Datagram, FramePlanBody, GpsHeartbeat, PlanLook, RxEntry

T0_US = 1_793_873_100_000_000
ICD_01_HEX = "a55a03100000000700065f84a0e5cb00000d00065f84a0e5cb0001ffffff069f311bb2"
ICD_02_HEX = (
    "a55a03110000000800065f84a0e2bdc000400000002a0000000000065f84a0e5cb0001000001000003e90000004d"
    "0100030100065f84a0e5cb0000004e2000018f7a000141b5000ce4c8000d810800000000971bc05b"
)
ICD_02_SEQ = 8
ICD_02_TIMESTAMP_US = T0_US - 200_000


def icd_01_datagram() -> Datagram:
    return Datagram(7, T0_US, GpsHeartbeat(gps_utc_us=T0_US, pps_locked=1, offset_ns=-250))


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
    return FramePlanBody(42, 0, T0_US, (look,), 0)


def plan_of(n_looks: int, n_rx: int, frame_id: int = 9) -> FramePlanBody:
    """`n_looks` looks of `n_rx` rx entries each, distinct in every field (ICD-03: 50 x 7)."""
    looks = tuple(
        PlanLook(
            look_id=2000 + i,
            task_id=100 + i,
            class_id=i % 4,
            waveform_id=1 + i % 5,
            t_start_us=T0_US + 20_100 * i,
            dwell_us=5_004 * (1 + i % 3),
            tx_az_mdeg=(1_000 * i) % 360_000,
            tx_el_mdeg=-9_000 + 700 * i,
            gate_start_m=845_000 + i,
            gate_end_m=885_000 + i,
            rx=tuple(RxEntry(10 * i + r - 3, -(5 * i + r)) for r in range(n_rx)),
        )
        for i in range(n_looks)
    )
    return FramePlanBody(42, frame_id, T0_US, looks, 0)
