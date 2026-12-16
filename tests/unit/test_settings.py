"""Settings: SRS_ prefix, *_FILE secrets, MySQL and Redis URLs, nothing secret in a repr.

Ported in shape from DATS_Samay_Scheduler/backend/tests/unit/test_settings.py (RULES R1.6).
"""

from __future__ import annotations

from fractions import Fraction
from pathlib import Path

import pytest
from pydantic import ValidationError
from tests.fixtures.passes import SUTRA_RADAR
from tests.fixtures.waveforms import DEFAULT_TABLE
from tests.golden.tier1_fixture import GT_CONFIG, task_of

from srs.core.settings import DEFAULT_MYSQL_PORT, DEFAULT_REDIS_PORT, Settings
from srs.domain.errors import InvariantError
from srs.domain.orbit.beam import BeamConfig
from srs.domain.orbit.errors import BeamConfigInvalid, WaveformTableInvalid
from srs.domain.tier1.capacity import admit_in_order
from srs.domain.tier1.config import Priority, Weights
from srs.domain.tier1.errors import ConfigInvalid
from srs.domain.tier1.task import WaitReason
from srs.domain.tier2.errors import Tier2ConfigInvalid

REQUIRED = {"SRS_DB_USER": "srs_api"}


def _env(monkeypatch: pytest.MonkeyPatch, values: dict[str, str]) -> None:
    for key, value in values.items():
        monkeypatch.setenv(key, value)


def test_reads_srs_prefixed_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    _env(
        monkeypatch,
        {
            **REQUIRED,
            "SRS_DB_PASSWORD": "pw",
            "SRS_DB_HOST": "db",
            "SRS_LOG_LEVEL": "WARNING",
            "SRS_GIT_SHA": "deadbee",
        },
    )
    settings = Settings()
    assert (settings.db_host, settings.db_port) == ("db", DEFAULT_MYSQL_PORT)
    assert (settings.redis_port, settings.db_name) == (DEFAULT_REDIS_PORT, "srs")
    assert (settings.log_level, settings.git_sha, settings.env) == ("WARNING", "deadbee", "dev")
    assert settings.db_password.get_secret_value() == "pw"


def test_password_comes_from_the_file_and_loses_its_newline(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    secret = tmp_path / "db_password"
    secret.write_text("s3cret-value\n", encoding="utf-8")
    _env(monkeypatch, {**REQUIRED, "SRS_DB_PASSWORD_FILE": str(secret)})
    settings = Settings()
    assert settings.db_password.get_secret_value() == "s3cret-value"
    assert "s3cret-value" not in repr(settings)


@pytest.mark.parametrize("prefix", ["DB", "REDIS"])
def test_password_and_password_file_together_are_an_error(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, prefix: str
) -> None:
    secret = tmp_path / "pw"
    secret.write_text("x", encoding="utf-8")
    _env(
        monkeypatch,
        {
            **REQUIRED,
            "SRS_DB_PASSWORD": "pw",
            f"SRS_{prefix}_PASSWORD": "pw",
            f"SRS_{prefix}_PASSWORD_FILE": str(secret),
        },
    )
    with pytest.raises(ValidationError, match="not both"):
        Settings()


def test_missing_password_is_an_error(monkeypatch: pytest.MonkeyPatch) -> None:
    _env(monkeypatch, REQUIRED)
    with pytest.raises(ValidationError, match="db_password"):
        Settings()


def test_missing_secret_file_is_an_error(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    _env(monkeypatch, {**REQUIRED, "SRS_DB_PASSWORD_FILE": str(tmp_path / "absent")})
    with pytest.raises(FileNotFoundError):
        Settings()


def test_mysql_urls_use_the_two_drivers_utf8mb4_and_escape_the_password() -> None:
    settings = Settings.model_validate(
        {"db_user": "srs_api", "db_password": "p@ss/w:rd", "db_host": "db", "db_name": "srs"}
    )
    tail = "srs_api:p%40ss%2Fw%3Ard@db:3306/srs?charset=utf8mb4"
    assert settings.mysql_async_url == f"mysql+asyncmy://{tail}"
    assert settings.mysql_sync_url == f"mysql+pymysql://{tail}"
    assert "p@ss" not in repr(settings)


def test_redis_url_with_and_without_a_password() -> None:
    plain = Settings.model_validate(
        {"db_user": "u", "db_password": "x", "redis_host": "redis", "redis_db": 2}
    )
    assert plain.redis_url == "redis://redis:6379/2"
    secured = Settings.model_validate(
        {"db_user": "u", "db_password": "x", "redis_host": "redis", "redis_password": "a/b"}
    )
    assert secured.redis_url == "redis://:a%2Fb@redis:6379/0"
    assert "a/b" not in repr(secured)


def test_settings_are_frozen() -> None:
    settings = Settings.model_validate({"db_user": "u", "db_password": "x"})
    with pytest.raises(ValidationError):
        settings.db_user = "other"  # type: ignore[misc]  # frozen model: the assignment must fail


def test_the_default_site_and_fence_are_the_sutra_values(monkeypatch: pytest.MonkeyPatch) -> None:
    """DEC-020 / ARCHITECTURE section 8: the configured defaults are the numbers of PHY-13/14."""
    _env(monkeypatch, {**REQUIRED, "SRS_DB_PASSWORD": "pw"})
    radar = Settings().radar_site()
    assert radar == SUTRA_RADAR
    assert (radar.site.lat_deg, radar.site.lon_deg, radar.site.height_m) == (
        26.235936,
        91.951668,
        112.59,
    )


def test_site_and_fence_are_overridable_by_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    _env(
        monkeypatch,
        {
            **REQUIRED,
            "SRS_DB_PASSWORD": "pw",
            "SRS_SITE_LAT_DEG": "13.0389",
            "SRS_FENCE_EL_MIN_DEG": "60",
            "SRS_FENCE_AZ_MIN_DEG": "-180",
            "SRS_FENCE_AZ_MAX_DEG": "180",
            "SRS_FENCE_EL_MAX_DEG": "90",
            "SRS_FENCE_RANGE_MAX_KM": "none",
            "SRS_T_MIN_S": "30",
        },
    )
    radar = Settings().radar_site()
    assert radar.site.lat_deg == 13.0389
    assert (radar.fence.el_min_deg, radar.fence.el_max_deg) == (60.0, 90.0)
    assert radar.fence.range_max_km is None
    assert radar.t_min_s == 30


def test_an_invalid_fence_is_refused_when_the_domain_value_is_built(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _env(monkeypatch, {**REQUIRED, "SRS_DB_PASSWORD": "pw", "SRS_FENCE_SCAN_LIMIT_DEG": "0"})
    with pytest.raises(InvariantError):
        Settings().radar_site()


def test_the_cue_model_defaults_and_overrides(monkeypatch: pytest.MonkeyPatch) -> None:
    """P02 T4 ASSUMPTION: k 3 (the PHY-23 3-sigma box) and kilometre-class error growth."""
    _env(monkeypatch, {**REQUIRED, "SRS_DB_PASSWORD": "pw"})
    model = Settings().cue_model()
    assert (model.k, model.sigma_epoch_m, model.sigma_growth_m_per_day) == (3.0, 1000.0, 1000.0)
    _env(
        monkeypatch,
        {
            **REQUIRED,
            "SRS_DB_PASSWORD": "pw",
            "SRS_CUE_K": "2",
            "SRS_CUE_SIGMA_GROWTH_M_PER_DAY": "500",
        },
    )
    assert (Settings().cue_model().k, Settings().cue_model().sigma_growth_m_per_day) == (2.0, 500.0)
    _env(monkeypatch, {**REQUIRED, "SRS_DB_PASSWORD": "pw", "SRS_CUE_K": "0"})
    with pytest.raises(InvariantError):
        Settings().cue_model()


def test_the_cue_model_has_the_age_squared_term_off_and_a_three_day_backstop(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """P04 D3: sigma2 defaults to 0 (PHY-23 unchanged), the stale backstop to 3 days; both are
    overridable and a bad value is refused when the domain value is built."""
    _env(monkeypatch, {**REQUIRED, "SRS_DB_PASSWORD": "pw"})
    model = Settings().cue_model()
    assert model.sigma_accel_m_per_day2 == 0.0
    assert model.stale_age_us == 3 * 86_400 * 1_000_000
    over = {**REQUIRED, "SRS_DB_PASSWORD": "pw"}
    _env(
        monkeypatch, {**over, "SRS_CUE_SIGMA_ACCEL_M_PER_DAY2": "50", "SRS_CUE_STALE_AGE_S": "7200"}
    )
    tuned = Settings().cue_model()
    assert (tuned.sigma_accel_m_per_day2, tuned.stale_age_us) == (50.0, 7_200_000_000)
    _env(monkeypatch, {**over, "SRS_CUE_SIGMA_ACCEL_M_PER_DAY2": "-1"})
    with pytest.raises(InvariantError):
        Settings().cue_model()
    _env(monkeypatch, {**over, "SRS_CUE_STALE_AGE_S": "0"})
    with pytest.raises(InvariantError):
        Settings().cue_model()


def test_the_text_none_is_a_valid_value_of_any_other_field(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """P02-R1-F01: only the fence range limit reads `none` as 'no limit'; a password of `none`
    stays the text `none`."""
    _env(monkeypatch, {**REQUIRED, "SRS_DB_PASSWORD": "none", "SRS_REDIS_PASSWORD": "None"})
    settings = Settings()
    assert settings.db_password.get_secret_value() == "none"
    assert settings.redis_password is not None
    assert settings.redis_password.get_secret_value() == "None"


@pytest.mark.parametrize("text", ["none", "None", "NONE"])
def test_the_fence_range_limit_reads_none_as_no_limit(
    monkeypatch: pytest.MonkeyPatch, text: str
) -> None:
    _env(monkeypatch, {**REQUIRED, "SRS_DB_PASSWORD": "pw", "SRS_FENCE_RANGE_MAX_KM": text})
    assert Settings().fence_range_max_km is None


def test_tier1_defaults_are_the_gt_core_header_and_the_sutra_values(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """GT_CORE Tier 1 header (weights, 140 / 7 / 0.70, 60 / 600) and Sutra priority values."""
    _env(monkeypatch, {**REQUIRED, "SRS_DB_PASSWORD": "pw"})
    config = Settings().tier1_config()
    assert config == GT_CONFIG
    assert config.budget.tx_occupancy_cap == Fraction(7, 10)  # exact, not 0.6999999999999999556


def test_the_cap_is_read_as_decimal_text_so_seven_tenths_fit(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """N1: through Settings, 7 tasks of occupancy 0.1 fit a cap of 0.70 and the 8th is TX_BUDGET."""
    _env(monkeypatch, {**REQUIRED, "SRS_DB_PASSWORD": "pw", "SRS_TIER1_TX_OCCUPANCY_CAP": "0.70"})
    budget = Settings().tier1_config().budget
    tasks = [task_of(n, 100_000, 1_000_000) for n in range(1, 9)]
    result = admit_in_order(budget, tasks)
    assert [t.task_id for t in result.admitted] == [1, 2, 3, 4, 5, 6, 7]
    assert [(r.task.task_id, r.reason) for r in result.refused] == [(8, WaitReason.TX_BUDGET)]


def test_tier1_values_are_overridable_by_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    _env(
        monkeypatch,
        {
            **REQUIRED,
            "SRS_DB_PASSWORD": "pw",
            "SRS_TIER1_W_P": "0.25",
            "SRS_TIER1_W_T": "0.25",
            "SRS_TIER1_W_M": "0.25",
            "SRS_TIER1_W_R": "0.25",
            "SRS_TIER1_RX_BEAMS_TOTAL": "70",
            "SRS_TIER1_ADMIT_LEAD_S": "30",
        },
    )
    config = Settings().tier1_config()
    assert config.weights == Weights(0.25, 0.25, 0.25, 0.25)
    assert (config.budget.rx_beams_total, config.admit_lead_s) == (70, 30)


def test_weights_that_do_not_sum_to_one_are_refused_when_the_config_is_built(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _env(monkeypatch, {**REQUIRED, "SRS_DB_PASSWORD": "pw", "SRS_TIER1_W_R": "0.09"})
    with pytest.raises(ConfigInvalid):
        Settings().tier1_config()


def test_the_candidate_policy_defaults_and_overrides(monkeypatch: pytest.MonkeyPatch) -> None:
    _env(monkeypatch, {**REQUIRED, "SRS_DB_PASSWORD": "pw"})
    policy = Settings().candidate_policy()
    assert (policy.priority, policy.revisit_us, policy.n_pulses, policy.dwell_us) == (
        Priority.NORMAL,
        1_000_000,
        10,
        None,
    )
    _env(
        monkeypatch,
        {**REQUIRED, "SRS_DB_PASSWORD": "pw", "SRS_TIER1_CANDIDATE_PRIORITY": "HIGH"},
    )
    assert Settings().candidate_policy().priority is Priority.HIGH


def test_the_default_waveform_table_is_the_test_fixture_table(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _env(monkeypatch, {**REQUIRED, "SRS_DB_PASSWORD": "pw"})
    table = Settings().waveform_table()
    assert table == DEFAULT_TABLE
    assert Settings().candidate_policy().waveforms == table


def test_waveform_settings_override_and_a_short_top_class_is_a_config_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    base = {**REQUIRED, "SRS_DB_PASSWORD": "pw"}
    _env(
        monkeypatch,
        {**base, "SRS_WAVEFORM_CLASS_LIMITS_KM": "1000,2020", "SRS_WAVEFORM_PULSE_WIDTH_US": "100"},
    )
    table = Settings().waveform_table()
    assert [entry.waveform_id for entry in table.classes] == [1, 2]
    assert table.classes[0].pri_us == 6_672 + 100
    _env(monkeypatch, {**base, "SRS_WAVEFORM_CLASS_LIMITS_KM": "1000,2000"})
    with pytest.raises(WaveformTableInvalid, match="top class"):  # 2000 < 2000 + the 20 km gate
        Settings().waveform_table()
    _env(monkeypatch, {**base, "SRS_WAVEFORM_CLASS_LIMITS_KM": "1000,abc"})
    with pytest.raises(WaveformTableInvalid, match="comma"):
        Settings().waveform_table()
    _env(monkeypatch, {**base, "SRS_WAVEFORM_CLASS_LIMITS_KM": "1000,500"})
    with pytest.raises(WaveformTableInvalid, match="rising"):
        Settings().waveform_table()
    _env(
        monkeypatch,
        {**base, "SRS_FENCE_RANGE_MAX_KM": "none", "SRS_WAVEFORM_CLASS_LIMITS_KM": "500"},
    )
    assert Settings().waveform_table().r_max_m == 500_000.0  # no fence limit: nothing to hold


def test_the_beamwidth_defaults_to_3_degrees_and_the_tx_beamwidth_follows_it(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _env(monkeypatch, {**REQUIRED, "SRS_DB_PASSWORD": "pw"})
    assert Settings().beam_config() == BeamConfig(3.0, 3.0)
    _env(monkeypatch, {**REQUIRED, "SRS_DB_PASSWORD": "pw", "SRS_BEAMWIDTH_DEG": "5"})
    assert Settings().beam_config() == BeamConfig(5.0, 5.0)
    _env(
        monkeypatch,
        {
            **REQUIRED,
            "SRS_DB_PASSWORD": "pw",
            "SRS_BEAMWIDTH_DEG": "1",
            "SRS_TX_BEAMWIDTH_DEG": "6",
        },
    )
    assert Settings().beam_config() == BeamConfig(1.0, 6.0)


@pytest.mark.parametrize("bad", ["2", "0", "4", "-3", "10"])
def test_a_beamwidth_outside_1_3_5_is_refused_at_start_up(
    monkeypatch: pytest.MonkeyPatch, bad: str
) -> None:
    _env(monkeypatch, {**REQUIRED, "SRS_DB_PASSWORD": "pw", "SRS_BEAMWIDTH_DEG": bad})
    with pytest.raises(BeamConfigInvalid):
        Settings().beam_config()


def test_tier2_defaults_and_the_start_up_check(monkeypatch: pytest.MonkeyPatch) -> None:
    base = {**REQUIRED, "SRS_DB_PASSWORD": "pw"}
    _env(monkeypatch, base)
    config = Settings().tier2_config()
    assert (config.frame_us, config.search_min_share, config.switch_guard_us) == (100_000, 0.2, 100)
    assert (config.age_promote, config.max_rx_per_frame, config.max_spill_per_frame) == (3, 140, 1)
    assert config.non_search_cap_us == 80_000
    _env(monkeypatch, {**base, "SRS_TIER2_MAX_RX_PER_FRAME": "70", "SRS_TIER2_AGE_PROMOTE": "5"})
    assert (Settings().tier2_config().max_rx_per_frame, Settings().tier2_config().age_promote) == (
        70,
        5,
    )


@pytest.mark.parametrize(
    "bad",
    [
        {"SRS_TIER2_SEARCH_MIN_SHARE": "1.0"},
        {"SRS_TIER2_MAX_SPILL_PER_FRAME": "2"},
        {"SRS_TIER2_AGE_PROMOTE": "0"},
        {"SRS_TIER2_SWITCH_GUARD_US": "-1"},
        {"SRS_FRAME_US": "70000"},
        {"SRS_TIER2_MAX_SPILL_PER_FRAME": "0"},  # the 134 760 us top class is over C: startup error
        {"SRS_TIER1_CANDIDATE_N_PULSES": "12"},  # 12 x 13476 + g > 2C
    ],
)
def test_a_bad_tier2_value_or_an_unplaceable_table_is_refused_at_start_up(
    monkeypatch: pytest.MonkeyPatch, bad: dict[str, str]
) -> None:
    _env(monkeypatch, {**REQUIRED, "SRS_DB_PASSWORD": "pw", **bad})
    with pytest.raises(Tier2ConfigInvalid):
        Settings().tier2_config()
