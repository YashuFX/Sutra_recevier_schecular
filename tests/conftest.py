"""Fixtures shared by every test directory: the throwaway MySQL `db-test` service.

Integration tests use the real MySQL, never SQLite or a mock (RULES R5.4). `make test-up` starts
the compose `db-test` service (tmpfs data, port `DB_TEST_HOST_PORT`, default 57307); the logins
and their secret files are the same ones the dev stack uses. Ported in spirit from
DATS_Samay_Scheduler/tests/db_fixtures.py (RULES R1.6), reduced to what Alembic needs.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.exc import SQLAlchemyError
from tests.db_support import (
    ALEMBIC_TIMEOUT_S,
    BACKEND_DIR,
    DB_TEST_HOST,
    DEFAULT_DB_TEST_PORT,
    DEFAULT_MIGRATE_SECRET,
    MIGRATE_LOGIN,
    REPO_ROOT,
    AlembicRunner,
)


@pytest.fixture(scope="session")
def migrate_env() -> dict[str, str]:
    """The environment of an Alembic run against `db-test`, as the `migrate` job gets it."""
    secret = Path(os.environ.get("DB_MIGRATE_PASSWORD_FILE") or DEFAULT_MIGRATE_SECRET)
    if not secret.is_absolute():
        secret = REPO_ROOT / secret
    env = {k: v for k, v in os.environ.items() if not k.startswith("SRS_")}
    env.update(
        SRS_DB_HOST=DB_TEST_HOST,
        SRS_DB_PORT=os.environ.get("DB_TEST_HOST_PORT") or DEFAULT_DB_TEST_PORT,
        SRS_DB_USER=MIGRATE_LOGIN,
        SRS_DB_PASSWORD_FILE=str(secret),
        SRS_ENV="test",
    )
    return env


@pytest.fixture(scope="session")
def db_test(migrate_env: dict[str, str]) -> str:
    """The sync URL of `db-test`; fails with the fix when the service is not running."""
    password = Path(migrate_env["SRS_DB_PASSWORD_FILE"]).read_text("utf-8").strip()
    url = (
        f"mysql+pymysql://{MIGRATE_LOGIN}:{password}@{DB_TEST_HOST}:{migrate_env['SRS_DB_PORT']}"
        "/srs?charset=utf8mb4"
    )
    try:
        with create_engine(url, connect_args={"connect_timeout": 3}).connect() as connection:
            connection.execute(text("SELECT 1"))
    except SQLAlchemyError as error:
        pytest.fail(f"db-test is not reachable: run `make test-up` ({type(error).__name__})")
    return url


@pytest.fixture
def alembic(migrate_env: dict[str, str], db_test: str) -> AlembicRunner:
    """Run `alembic <args>` from backend/ as a subprocess, exactly like the `migrate` job."""

    def run(*args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(  # noqa: S603 -- fixed argv, this interpreter
            [sys.executable, "-m", "alembic", *args],
            cwd=BACKEND_DIR,
            env=migrate_env,
            capture_output=True,
            text=True,
            check=False,
            timeout=ALEMBIC_TIMEOUT_S,
        )

    return run
