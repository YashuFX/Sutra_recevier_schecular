"""Correlation id: accepted when well formed, replaced when not; scoped to a request.

Ported from DATS_Samay_Scheduler/backend/tests/unit/test_correlation.py (RULES R1.6).
"""

from __future__ import annotations

import uuid

import pytest

from srs.core.correlation import (
    MAX_REQUEST_ID_LENGTH,
    NO_REQUEST,
    accept_or_generate,
    correlation_scope,
    current_corr_id,
)


@pytest.mark.parametrize("value", ["t-1", "req_42.a:b", "A" * MAX_REQUEST_ID_LENGTH])
def test_well_formed_ids_are_kept(value: str) -> None:
    assert accept_or_generate(value) == value


@pytest.mark.parametrize(
    "value", [None, "", "has space", "line\nbreak", "A" * (MAX_REQUEST_ID_LENGTH + 1), "café"]
)
def test_missing_or_hostile_ids_become_a_uuid4(value: str | None) -> None:
    generated = accept_or_generate(value)
    assert uuid.UUID(generated).version == 4


def test_scope_binds_and_restores() -> None:
    assert current_corr_id() == NO_REQUEST
    with correlation_scope("t-1") as bound:
        assert bound == current_corr_id() == "t-1"
    assert current_corr_id() == NO_REQUEST
