"""Constants and helpers for the tests that use the throwaway MySQL `db-test`.

Plain module (not a conftest) so tests can import it by name.
"""

from __future__ import annotations

import subprocess
from collections.abc import Callable
from pathlib import Path

from sqlalchemy import create_engine, text

REPO_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = REPO_ROOT / "backend"
DEFAULT_DB_TEST_PORT = "57307"  # ADR 0001; `make` exports DB_TEST_HOST_PORT from .env
DB_TEST_HOST = "127.0.0.1"
MIGRATE_LOGIN = "srs_migrate"
DEFAULT_MIGRATE_SECRET = REPO_ROOT / "secrets" / "db_migrate_password"
ALEMBIC_TIMEOUT_S = 25  # below the 30 s pytest-timeout, so a hang fails with a clear message

AlembicRunner = Callable[..., subprocess.CompletedProcess[str]]


def stored_revisions(db_url: str) -> list[str]:
    """The `alembic_version` rows of db-test (empty before the first upgrade or after base)."""
    engine = create_engine(db_url)
    try:
        with engine.connect() as connection:
            rows = connection.execute(text("SELECT version_num FROM alembic_version")).all()
    finally:
        engine.dispose()
    return [str(row[0]) for row in rows]
