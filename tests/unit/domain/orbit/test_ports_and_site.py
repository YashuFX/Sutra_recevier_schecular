"""The propagator port value object and the site: shapes and ranges are checked (P02 T1).

Ported from DATS_Samay_Scheduler/backend/tests/unit/domain/test_ephemeris_ports.py (RULES R1.6);
the fence box (DEC-020) replaces Samay's cone half angle.
"""

from __future__ import annotations

import math
from dataclasses import replace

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
from srs.domain.orbit.site import DEFAULT_T_MIN_S, Fence, RadarSite, Site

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


FENCE = Fence(
    boresight_az_deg=0.0,
    boresight_el_deg=35.3,
    az_min_deg=-60.0,
    az_max_deg=60.0,
    el_min_deg=10.0,
    el_max_deg=70.0,
    range_min_km=0.0,
    range_max_km=2000.0,
    scan_limit_deg=70.0,
)


def test_radar_site_keeps_its_fence_and_the_t_min_default() -> None:
    radar = RadarSite(SITE, FENCE)
    assert radar.fence is FENCE
    assert radar.t_min_s == DEFAULT_T_MIN_S == 20


def test_the_boresight_vector_follows_az_and_el() -> None:
    east_up = replace(FENCE, boresight_az_deg=90.0, boresight_el_deg=45.0)
    assert east_up.boresight_enu == pytest.approx((math.sqrt(0.5), 0.0, math.sqrt(0.5)), abs=1e-12)
    zenith = replace(FENCE, boresight_el_deg=90.0)
    assert zenith.boresight_enu == pytest.approx((0.0, 0.0, 1.0), abs=1e-12)


def test_radar_site_refuses_a_non_positive_t_min() -> None:
    with pytest.raises(InvariantError) as raised:
        RadarSite(SITE, FENCE, t_min_s=0)
    assert raised.value.field == "t_min_s"


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("boresight_el_deg", 90.5),
        ("az_max_deg", -61.0),  # below az_min
        ("az_min_deg", -181.0),
        ("az_max_deg", 181.0),
        ("el_max_deg", 9.0),  # below el_min
        ("el_max_deg", 91.0),
        ("range_min_km", -1.0),
        ("range_max_km", 0.0),  # not above range_min
        ("scan_limit_deg", 0.0),
        ("scan_limit_deg", 180.5),
    ],
)
def test_fence_refuses_a_bad_limit_and_names_the_field(field: str, value: float) -> None:
    with pytest.raises(InvariantError) as raised:
        replace(FENCE, **{field: value})
    assert raised.value.field == field


def test_a_fence_without_an_upper_range_limit_is_valid() -> None:
    assert replace(FENCE, range_max_km=None).range_max_km is None
