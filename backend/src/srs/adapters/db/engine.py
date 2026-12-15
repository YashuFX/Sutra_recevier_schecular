"""The async MySQL engine of the API process (asyncmy, ADR 0001)."""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from srs.core.settings import Settings


def create_engine(settings: Settings) -> AsyncEngine:
    """An engine that connects lazily: building it never touches the network.

    `pool_pre_ping` keeps a restarted database from poisoning pooled connections; the connect
    timeout bounds how long a readiness probe can hang on a dead host.
    """
    return create_async_engine(
        settings.mysql_async_url,
        pool_pre_ping=True,
        connect_args={"connect_timeout": settings.db_connect_timeout_s},
    )
