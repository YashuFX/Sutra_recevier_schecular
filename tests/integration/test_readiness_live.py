"""The readiness checks against the real MySQL `db-test` (what the unit tests fake).

`/health/ready` is 200 only when the database is at the code's Alembic head (PLT-G07); here the
real asyncmy driver and a real `alembic_version` table decide it.
"""

from __future__ import annotations

import asyncio
from pathlib import Path

import pytest
from tests.db_support import BACKEND_DIR, AlembicRunner

from srs.adapters.db.engine import create_engine
from srs.adapters.db.readiness import DatabaseCheck, MigrationCheck
from srs.core.settings import Settings

pytestmark = pytest.mark.integration

HEAD = "0001"
TIMEOUT_S = 5


@pytest.fixture
def live_settings(migrate_env: dict[str, str]) -> Settings:
    password = Path(migrate_env["SRS_DB_PASSWORD_FILE"]).read_text("utf-8").strip()
    return Settings.model_validate(
        {
            "db_host": migrate_env["SRS_DB_HOST"],
            "db_port": int(migrate_env["SRS_DB_PORT"]),
            "db_user": migrate_env["SRS_DB_USER"],
            "db_password": password,
        }
    )


def test_database_and_migration_checks_follow_the_alembic_revision(
    alembic: AlembicRunner, live_settings: Settings
) -> None:
    asyncio.run(_exercise(alembic, live_settings))


async def _exercise(alembic: AlembicRunner, live_settings: Settings) -> None:
    engine = create_engine(live_settings)
    ini = BACKEND_DIR / "alembic.ini"
    try:
        database = DatabaseCheck(engine, timeout_s=TIMEOUT_S)
        migrations = MigrationCheck(engine, alembic_ini=ini, timeout_s=TIMEOUT_S)
        assert alembic("upgrade", "head").returncode == 0
        assert (await database.check()).ok
        at_head = await migrations.check()
        assert at_head.ok
        assert at_head.detail == {"revision": HEAD, "head": HEAD}
        assert alembic("downgrade", "-1").returncode == 0
        behind = await migrations.check()
        assert not behind.ok
        assert behind.detail == {"revision": None, "head": HEAD}
    finally:
        assert alembic("upgrade", "head").returncode == 0
        await engine.dispose()
