"""The propagator port value object and the site: shapes and ranges are checked (P02 T1).

Ported from DATS_Samay_Scheduler/backend/tests/unit/domain/test_ephemeris_ports.py (RULES R1.6).
"""

from __future__ import annotations

import numpy as np
import pytest

from srs.domain.errors import InvariantError
from srs.domain.orbit.elements import OrbitElementSet
from srs.domain.orbit.ports import (
    FloatArray,
    Propagator,
    TimesUs,
    TopoSamples,
    propagator_sampler,
)
from srs.domain.orbit.site import RadarSite, Site

SITE = Site(13.0389, 77.5124, 920.0)


def make(count: int, enu_rows: int | None = None) -> TopoSamples:
    rows = count if enu_rows is None else enu_rows
    return TopoSamples(
        t_us=np.arange(count, dtype=np.int64),
        enu=np.zeros((rows, 3)),
        range_m=np.zeros(count),
        range_rate_mps=np.zeros(count),
    )


def test_consistent_shapes_are_accepted() -> None:
    assert make(4).t_us.shape == (4,)


@pytest.mark.parametrize("field", ["enu", "range_m", "range_rate_mps"])
def test_mismatched_shapes_are_rejected_and_name_the_field(field: str) -> None:
    good = make(4)
    columns: dict[str, FloatArray] = {
        "enu": good.enu,
        "range_m": good.range_m,
        "range_rate_mps": good.range_rate_mps,
    }
    columns[field] = np.zeros((3, 3)) if field == "enu" else np.zeros(3)
    with pytest.raises(InvariantError) as raised:
        TopoSamples(t_us=good.t_us, **columns)
    assert raised.value.field == field


class FakePropagator:
    def sample(self, orbit: OrbitElementSet, site: Site, times_us: TimesUs) -> TopoSamples:
        return make(times_us.shape[0])


def test_a_plain_class_satisfies_the_protocol_and_binds_to_one_target() -> None:
    propagator: Propagator = FakePropagator()
    assert propagator.sample(None, SITE, np.zeros(2, dtype=np.int64)).t_us.shape == (2,)  # type: ignore[arg-type]  # the fake ignores the orbit
    sampler = propagator_sampler(propagator, None, SITE)  # type: ignore[arg-type]  # same fake
    assert sampler(np.zeros(3, dtype=np.int64)).enu.shape == (3, 3)


@pytest.mark.parametrize(("lat", "lon"), [(90.1, 0.0), (-90.1, 0.0), (0.0, 180.1), (0.0, -180.1)])
def test_site_refuses_out_of_range_coordinates(lat: float, lon: float) -> None:
    with pytest.raises(InvariantError):
        Site(lat, lon, 0.0)


def test_radar_site_defaults_are_the_configured_test_values() -> None:
    radar = RadarSite(SITE)
    assert radar.boresight_enu == (0.0, 0.0, 1.0)
    assert radar.fov_half_angle_deg == 30.0
    assert radar.t_min_s == 20


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("fov_half_angle_deg", 0.0),
        ("fov_half_angle_deg", 90.5),
        ("t_min_s", 0),
        ("boresight_enu", (0.0, 0.0, 0.0)),
    ],
)
def test_radar_site_refuses_a_bad_setting(field: str, value: object) -> None:
    with pytest.raises(InvariantError) as raised:
        RadarSite(SITE, **{field: value})  # type: ignore[arg-type]  # a deliberately wrong value
    assert raised.value.field == field
