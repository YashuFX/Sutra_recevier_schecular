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

from pydantic import SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DEFAULT_MYSQL_PORT = 3306  # the in-network port of the db container, not the host mapping
DEFAULT_REDIS_PORT = 6379  # the in-network port of the redis container
DEFAULT_DB_CONNECT_TIMEOUT_S = 2  # ASSUMPTION: keeps /health/ready answering while the db is down
DEFAULT_SERVICE_NAME = "srs-api"
DB_CHARSET = "utf8mb4"  # ADR 0001: the schema and every connection are utf8mb4
# Secret-bearing settings that may come from a `<name>_file` instead of the environment value.
_SECRET_FILE_PREFIXES = ("db", "redis")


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

    redis_host: str = "localhost"
    redis_port: int = DEFAULT_REDIS_PORT
    redis_db: int = 0
    redis_password: SecretStr | None = None
    redis_password_file: Path | None = None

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
