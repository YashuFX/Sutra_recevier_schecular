"""Settings: SRS_ prefix, *_FILE secrets, MySQL and Redis URLs, nothing secret in a repr.

Ported in shape from DATS_Samay_Scheduler/backend/tests/unit/test_settings.py (RULES R1.6).
"""

from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError
from tests.fixtures.passes import SUTRA_RADAR

from srs.core.settings import DEFAULT_MYSQL_PORT, DEFAULT_REDIS_PORT, Settings
from srs.domain.errors import InvariantError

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
