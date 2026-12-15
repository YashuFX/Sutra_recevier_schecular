"""Alembic environment: PyMySQL URL from the `SRS_DB_*` settings, JSON logs (RULES R6.4, R6.8).

Ported from DATS_Samay_Scheduler/backend/migrations/env.py (RULES R1.6), moved from asyncpg to
the synchronous PyMySQL driver: a migration is a short one-shot job, so an async engine adds
nothing. MySQL DDL commits implicitly, so a failed migration is not rolled back: write each
revision so that it can be re-run, or split it.
"""

from __future__ import annotations

from alembic import context
from sqlalchemy import create_engine, pool
from sqlalchemy.engine import Connection

from srs.adapters.db.base import metadata
from srs.core.clock import SystemClock
from srs.core.logging import configure_logging
from srs.core.settings import Settings

MIGRATE_SERVICE_NAME = "srs-migrate"

settings = Settings()  # required fields come from the environment
configure_logging(
    level=settings.log_level,
    service=MIGRATE_SERVICE_NAME,
    version=settings.git_sha,
    clock=SystemClock(),
)


def _configure(connection: Connection) -> None:
    context.configure(
        connection=connection,
        target_metadata=metadata,
        compare_type=True,
        compare_server_default=True,
    )


def run_migrations_online() -> None:
    # NullPool: the job opens one connection and exits; nothing is pooled across revisions.
    engine = create_engine(settings.mysql_sync_url, poolclass=pool.NullPool)
    with engine.connect() as connection:
        _configure(connection)
        with context.begin_transaction():
            context.run_migrations()
    engine.dispose()


if context.is_offline_mode():
    raise SystemExit("offline (--sql) migrations are not supported: use a database")
run_migrations_online()
