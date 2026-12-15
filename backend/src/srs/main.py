"""Composition root of the API process (RULES A5): the only place that wires adapters to ports.

Ported from DATS_Samay_Scheduler/backend/src/dats_samay/main.py (RULES R1.6), reduced to the P00
skeleton: logging, correlation, metrics and the health routes.
`uvicorn srs.main:create_app --factory` builds the app from the environment; tests pass their own
settings, clock and readiness checks. The app never migrates itself (R6.4): the one-shot `migrate`
service does, and `/health/ready` only reports whether the schema is current.
"""

from __future__ import annotations

from collections.abc import Sequence
from importlib.metadata import version as distribution_version

from fastapi import FastAPI

from srs.adapters.bus.readiness import RedisCheck
from srs.adapters.db.engine import create_engine
from srs.adapters.db.readiness import DatabaseCheck, MigrationCheck
from srs.api.health import build_health_router
from srs.api.metrics import build_metrics_router
from srs.api.middleware import CorrelationMiddleware
from srs.app.readiness import ReadinessCheck
from srs.core.clock import Clock, SystemClock
from srs.core.logging import configure_logging
from srs.core.metrics import Metrics
from srs.core.settings import Settings


def default_checks(settings: Settings) -> list[ReadinessCheck]:
    """MySQL reachable, schema at the Alembic head, Redis answers PING (PLT-G07)."""
    timeout_s = settings.db_connect_timeout_s
    engine = create_engine(settings)
    return [
        DatabaseCheck(engine, timeout_s=timeout_s),
        MigrationCheck(engine, alembic_ini=settings.alembic_ini, timeout_s=timeout_s),
        RedisCheck(settings.redis_url, timeout_s=timeout_s),
    ]


def create_app(
    settings: Settings | None = None,
    *,
    clock: Clock | None = None,
    checks: Sequence[ReadinessCheck] | None = None,
) -> FastAPI:
    """Build the FastAPI app. With no arguments it reads `SRS_*` from the environment.

    `checks` replaces the default readiness checks; tests use it to run without a database.
    """
    settings = settings or Settings()
    clock = clock or SystemClock()
    configure_logging(
        level=settings.log_level,
        service=settings.service_name,
        version=settings.git_sha,
        clock=clock,
    )
    metrics = Metrics(version=settings.git_sha)
    ready_checks = checks if checks is not None else default_checks(settings)
    app = FastAPI(title="Sutra Receiver Scheduler API", version=distribution_version("srs"))
    app.add_middleware(CorrelationMiddleware, metrics=metrics, clock=clock)
    health = build_health_router(
        service=settings.service_name, version=settings.git_sha, checks=ready_checks
    )
    for router in (health, build_metrics_router(metrics)):
        app.include_router(router)
    return app
