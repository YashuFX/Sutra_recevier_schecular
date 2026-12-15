"""Cue box argument errors name the argument that is wrong (P02-R1-F06)."""

from __future__ import annotations

import pytest

from srs.domain.errors import InvariantError
from srs.domain.orbit.cue import cue_half_angle_deg


@pytest.mark.parametrize(
    ("k", "sigma_m", "field"), [(0.0, 1000.0, "k"), (3.0, -1.0, "sigma_m")], ids=["k", "sigma"]
)
def test_a_bad_argument_is_reported_under_its_name(k: float, sigma_m: float, field: str) -> None:
    with pytest.raises(InvariantError) as error:
        cue_half_angle_deg(k, sigma_m, 1_000_000.0)
    assert error.value.field == field
