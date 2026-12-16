"""Builders for the compiler tests (unit and golden): configuration, specs over `LinearSky`, packs.

Test support only. The configuration is `Settings.compiler_config()` with its defaults (the
Sutra site and fence, 3 deg beamwidth, the 250 km class table), so the tests also exercise the
real configuration path; `T2_TABLE` is the one-class table whose PRI is 5000 us, so the T2-01
dwells (10, 20, 25 ms) are whole numbers of pulses (2, 4, 5).
"""

from __future__ import annotations

from dataclasses import replace

from tests.fixtures.sky import SKY_SITE, LinearSky, sky_orbit

from srs.core.settings import Settings
from srs.domain.compiler.config import CompilerConfig
from srs.domain.compiler.spec import LookSpec, TargetGeometry
from srs.domain.orbit.waveform import WaveformClass, WaveformTable, look_waveform
from srs.domain.orbit.waveform import dwell_us as table_dwell_us
from srs.domain.tier2.model import FramePack, LookClass, PlacedLook

T0_US = 1_793_873_100_000_000  # GT_ICD ICD-01 T0
FRAME_US = 100_000
FRAME_K = 1_000
T_FRAME_US = T0_US + FRAME_K * FRAME_US

T2_TABLE = WaveformTable(
    (WaveformClass(1, 740_000.0, 5_000, 0, 0),), gate_half_length_m=20_000.0, max_duty=0.10
)


def default_config() -> CompilerConfig:
    return Settings.model_validate({"db_user": "t", "db_password": "t"}).compiler_config()


def t2_config() -> CompilerConfig:
    return replace(default_config(), waveforms=T2_TABLE)


def sky_at(
    az_deg: float = 30.0,
    el_deg: float = 45.0,
    range_m: float = 865_000.0,
    **rates: float,
) -> LinearSky:
    return LinearSky(T_FRAME_US, az_deg, el_deg, range_m, **rates)


def spec_of(sky: LinearSky, waveform_id: int, n_pulses: int, **kw: float) -> LookSpec:
    return LookSpec(TargetGeometry(sky, sky_orbit(), SKY_SITE), waveform_id, n_pulses, **kw)


def placed(
    look_id: int,
    offset_us: int,
    dwell_us: int,
    cls: LookClass = LookClass.TRACK,
    n_rx: int = 1,
    task_id: int | None = None,
) -> PlacedLook:
    return PlacedLook(
        look_id, look_id if task_id is None else task_id, cls, offset_us, dwell_us, n_rx
    )


def pack_of(*looks: PlacedLook, frame_k: int = FRAME_K) -> FramePack:
    return FramePack(frame_k, 0, tuple(looks), (), 0)


def one_look(
    cfg: CompilerConfig, sky: LinearSky | None = None, n_rx: int = 1, n_pulses: int = 10
) -> tuple[FramePack, dict[int, LookSpec]]:
    """One look whose waveform is the class of `sky`'s range; dwell from the table (D2)."""
    sky = sky or sky_at()
    waveform_id, dwell = look_waveform(sky.range_m, sky.range_m, n_pulses, cfg.waveforms)
    assert dwell == table_dwell_us(waveform_id, n_pulses, cfg.waveforms)
    return pack_of(placed(7, 0, dwell, n_rx=n_rx)), {7: spec_of(sky, waveform_id, n_pulses)}
