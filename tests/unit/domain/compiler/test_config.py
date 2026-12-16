"""CompilerConfig and `Settings.compiler_config()` (P05 D5, D6, D11)."""

from __future__ import annotations

from dataclasses import replace

import pytest
from tests.fixtures.compiling import default_config

from srs.core.settings import Settings
from srs.domain.compiler.config import DEFAULT_ICD_CLASS, PointingFrame, pointing_frame_of
from srs.domain.compiler.errors import CompilerConfigInvalid
from srs.domain.tier2.model import LookClass

BASE_ENV = {"SRS_DB_USER": "t", "SRS_DB_PASSWORD": "t"}


def _settings(monkeypatch: pytest.MonkeyPatch, **env: str) -> Settings:
    for key, value in {**BASE_ENV, **env}.items():
        monkeypatch.setenv(key, value)
    return Settings()


def test_the_defaults_are_the_dec_028_class_table_and_the_absolute_frame() -> None:
    cfg = default_config()
    assert dict(cfg.class_bytes) == {
        LookClass.CONFIRM: 0,
        LookClass.TRACK: 1,
        LookClass.CUED: 2,
        LookClass.SEARCH: 3,
    }
    assert dict(DEFAULT_ICD_CLASS) == dict(cfg.class_bytes)
    assert cfg.pointing_frame is PointingFrame.ABSOLUTE_AZEL
    assert cfg.max_rx_per_frame == 140
    assert cfg.beam.beamwidth_deg == 3.0


def test_the_class_table_comes_from_configuration(monkeypatch: pytest.MonkeyPatch) -> None:
    cfg = _settings(
        monkeypatch, SRS_COMPILER_CLASS_TRACK="11", SRS_COMPILER_CLASS_SEARCH="14"
    ).compiler_config()
    assert [cfg.class_byte(c) for c in LookClass] == [0, 11, 2, 14]


def test_max_rx_per_frame_up_to_256_is_accepted_257_is_refused_at_start_up(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ok = _settings(monkeypatch, SRS_TIER2_MAX_RX_PER_FRAME="256").compiler_config()
    assert ok.max_rx_per_frame == 256
    with pytest.raises(CompilerConfigInvalid) as raised:
        _settings(monkeypatch, SRS_TIER2_MAX_RX_PER_FRAME="257").compiler_config()
    assert raised.value.field == "max_rx_per_frame"


@pytest.mark.parametrize(
    "bad",
    [
        {"SRS_COMPILER_CLASS_TRACK": "256"},
        {"SRS_COMPILER_CLASS_TRACK": "-1"},
        {"SRS_COMPILER_CLASS_TRACK": "0"},  # equals CONFIRM: the board could not tell them apart
        {"SRS_COMPILER_POINTING_FRAME": "ARRAY_FRAME"},  # not built (Q-board)
    ],
)
def test_a_bad_compiler_value_is_refused_at_start_up(
    monkeypatch: pytest.MonkeyPatch, bad: dict[str, str]
) -> None:
    with pytest.raises(CompilerConfigInvalid):
        _settings(monkeypatch, **bad).compiler_config()


def test_a_class_table_that_misses_a_class_is_refused() -> None:
    with pytest.raises(CompilerConfigInvalid):
        replace(default_config(), class_bytes={LookClass.TRACK: 1})


def test_the_pointing_frame_is_read_by_name() -> None:
    assert pointing_frame_of("ABSOLUTE_AZEL") is PointingFrame.ABSOLUTE_AZEL
    with pytest.raises(CompilerConfigInvalid):
        pointing_frame_of("absolute")
