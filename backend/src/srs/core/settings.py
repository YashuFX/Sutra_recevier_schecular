"""Runtime settings: `SRS_*` environment variables, secrets from `*_FILE` (RULES R6.7).

Ported from DATS_Samay_Scheduler/backend/src/dats_samay/core/settings.py (RULES R1.6), reduced to
the P00 needs and moved from PostgreSQL to MySQL 8.4 plus Redis 7 (DEC-010).

`SRS_DB_PASSWORD_FILE=/run/secrets/db_api_password` is read once at start-up; the value is held
as a `SecretStr`, so it never shows up in a repr, a log line or a traceback. The URL helpers build
plain strings (this module must not import SQLAlchemy: `api` reaches it, RULES A3) and the string
carries the password: pass it to a driver, never to a logger.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Literal
from urllib.parse import quote

from pydantic import SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from srs.domain.orbit.cue import CueModel
from srs.domain.orbit.site import DEFAULT_T_MIN_S, Fence, RadarSite, Site

DEFAULT_MYSQL_PORT = 3306  # the in-network port of the db container, not the host mapping
DEFAULT_REDIS_PORT = 6379  # the in-network port of the redis container
DEFAULT_DB_CONNECT_TIMEOUT_S = 2  # ASSUMPTION: keeps /health/ready answering while the db is down
DEFAULT_SERVICE_NAME = "srs-api"
DB_CHARSET = "utf8mb4"  # ADR 0001: the schema and every connection are utf8mb4
# Secret-bearing settings that may come from a `<name>_file` instead of the environment value.
_SECRET_FILE_PREFIXES = ("db", "redis")

# The radar site and its fence box: the Sutra values (DEC-020, ARCHITECTURE section 8). Every one
# is overridable with SRS_SITE_* / SRS_FENCE_*; the domain holds no site literal. Q-site2 (open):
# the Sutra front end puts the RX aperture about 450 m from this backend radar point.
# Source: Sutra backend/propagation/config.yaml `radar:`.
DEFAULT_SITE_LAT_DEG = 26.235936  # Guwahati
DEFAULT_SITE_LON_DEG = 91.951668
DEFAULT_SITE_HEIGHT_M = 112.59
# Source: Sutra frontend/.../simulation/site.ts `FENCE` (boresight, scan limit) and
# backend/propagation/config.yaml `fov:` (az, el and range limits).
DEFAULT_FENCE_BORESIGHT_AZ_DEG = 0.0  # true north
DEFAULT_FENCE_BORESIGHT_EL_DEG = 35.3
DEFAULT_FENCE_AZ_MIN_DEG = -60.0  # relative to the boresight azimuth
DEFAULT_FENCE_AZ_MAX_DEG = 60.0
DEFAULT_FENCE_EL_MIN_DEG = 10.0
DEFAULT_FENCE_EL_MAX_DEG = 70.0
DEFAULT_FENCE_RANGE_MIN_KM = 0.0
DEFAULT_FENCE_RANGE_MAX_KM = 2000.0
DEFAULT_FENCE_SCAN_LIMIT_DEG = 70.0  # off the array boresight
# Cue box (P02 T4, PHY-23). ASSUMPTION: no golden fixes k or the error growth. k = 3 is the
# 3-sigma box of GT PHY-23; 1 km at epoch plus 1 km/day is an order-of-magnitude along-track figure
# for a linear model valid for about 500-900 km altitude (Physics sign-off P02 F-03: age-squared
# term and calibration later). The literature it was recalled from (Vallado and Cefola, AAS 12-202,
# 2012; Flohrer et al., AMOS 2008) is UNVERIFIED (from memory; not looked up).
DEFAULT_CUE_K = 3.0
DEFAULT_CUE_SIGMA_EPOCH_M = 1000.0
DEFAULT_CUE_SIGMA_GROWTH_M_PER_DAY = 1000.0
NONE_TEXT = "none"  # SRS_FENCE_RANGE_MAX_KM=none means no upper range limit


class Settings(BaseSettings):
    """All configuration of the backend processes, validated once at start-up."""

    model_config = SettingsConfigDict(env_prefix="SRS_", extra="ignore", frozen=True)

    env: Literal["dev", "test", "prod"] = "dev"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    service_name: str = DEFAULT_SERVICE_NAME
    git_sha: str = "unknown"  # baked into the image by the GIT_SHA build arg (PLT-G01, PLT-G07)
    alembic_ini: Path = Path("alembic.ini")  # relative to the working directory (/app in Docker)

    db_host: str = "localhost"
    db_port: int = DEFAULT_MYSQL_PORT
    db_name: str = "srs"
    db_user: str
    db_password: SecretStr
    db_password_file: Path | None = None
    db_connect_timeout_s: int = DEFAULT_DB_CONNECT_TIMEOUT_S

    site_lat_deg: float = DEFAULT_SITE_LAT_DEG
    site_lon_deg: float = DEFAULT_SITE_LON_DEG
    site_height_m: float = DEFAULT_SITE_HEIGHT_M
    fence_boresight_az_deg: float = DEFAULT_FENCE_BORESIGHT_AZ_DEG
    fence_boresight_el_deg: float = DEFAULT_FENCE_BORESIGHT_EL_DEG
    fence_az_min_deg: float = DEFAULT_FENCE_AZ_MIN_DEG
    fence_az_max_deg: float = DEFAULT_FENCE_AZ_MAX_DEG
    fence_el_min_deg: float = DEFAULT_FENCE_EL_MIN_DEG
    fence_el_max_deg: float = DEFAULT_FENCE_EL_MAX_DEG
    fence_range_min_km: float = DEFAULT_FENCE_RANGE_MIN_KM
    fence_range_max_km: float | None = DEFAULT_FENCE_RANGE_MAX_KM
    fence_scan_limit_deg: float = DEFAULT_FENCE_SCAN_LIMIT_DEG
    t_min_s: int = DEFAULT_T_MIN_S  # ASSUMPTION (as in Samay): shortest pass worth planning
    cue_k: float = DEFAULT_CUE_K
    cue_sigma_epoch_m: float = DEFAULT_CUE_SIGMA_EPOCH_M
    cue_sigma_growth_m_per_day: float = DEFAULT_CUE_SIGMA_GROWTH_M_PER_DAY

    redis_host: str = "localhost"
    redis_port: int = DEFAULT_REDIS_PORT
    redis_db: int = 0
    redis_password: SecretStr | None = None
    redis_password_file: Path | None = None

    @field_validator("fence_range_max_km", mode="before")
    @classmethod
    def _none_text_is_no_limit(cls, value: Any) -> Any:
        """`none` means no upper range limit for this field only (P02-R1-F01): a model-wide
        none-string would also turn a password spelled `none` into `None`."""
        if isinstance(value, str) and value.strip().lower() == NONE_TEXT:
            return None
        return value

    @model_validator(mode="before")
    @classmethod
    def _password_from_file(cls, data: Any) -> Any:
        """Fill each `*_password` from its `*_password_file`; setting both is a configuration
        error (the same rule for the database login and for Redis)."""
        if not isinstance(data, dict):
            return data
        filled = dict(data)
        for prefix in _SECRET_FILE_PREFIXES:
            file_key, password_key = f"{prefix}_password_file", f"{prefix}_password"
            if not filled.get(file_key):
                continue
            if filled.get(password_key):
                name = f"SRS_{prefix.upper()}_PASSWORD"
                raise ValueError(f"set {name} or {name}_FILE, not both")
            filled[password_key] = Path(filled[file_key]).read_text(encoding="utf-8").rstrip("\r\n")
        return filled

    def radar_site(self) -> RadarSite:
        """The configured site, fence box and minimum pass length as a domain value."""
        return RadarSite(
            Site(self.site_lat_deg, self.site_lon_deg, self.site_height_m),
            Fence(
                boresight_az_deg=self.fence_boresight_az_deg,
                boresight_el_deg=self.fence_boresight_el_deg,
                az_min_deg=self.fence_az_min_deg,
                az_max_deg=self.fence_az_max_deg,
                el_min_deg=self.fence_el_min_deg,
                el_max_deg=self.fence_el_max_deg,
                range_min_km=self.fence_range_min_km,
                range_max_km=self.fence_range_max_km,
                scan_limit_deg=self.fence_scan_limit_deg,
            ),
            self.t_min_s,
        )

    def cue_model(self) -> CueModel:
        """The configured cue box growth model as a domain value."""
        return CueModel(self.cue_k, self.cue_sigma_epoch_m, self.cue_sigma_growth_m_per_day)

    def _mysql_url(self, scheme: str) -> str:
        user = quote(self.db_user, safe="")
        password = quote(self.db_password.get_secret_value(), safe="")
        return (
            f"{scheme}://{user}:{password}@{self.db_host}:{self.db_port}/{self.db_name}"
            f"?charset={DB_CHARSET}"
        )

    @property
    def mysql_async_url(self) -> str:
        """The asyncmy URL of the API's pool. Contains the password: never log it."""
        return self._mysql_url("mysql+asyncmy")

    @property
    def mysql_sync_url(self) -> str:
        """The PyMySQL URL (Alembic, Celery workers). Contains the password: never log it."""
        return self._mysql_url("mysql+pymysql")

    @property
    def redis_url(self) -> str:
        """The Redis URL (Celery broker and backend, PING). Contains the password if set."""
        auth = ""
        if self.redis_password is not None:
            auth = f":{quote(self.redis_password.get_secret_value(), safe='')}@"
        return f"redis://{auth}{self.redis_host}:{self.redis_port}/{self.redis_db}"
