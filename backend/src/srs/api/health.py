"""`GET /health/live` and `GET /health/ready` (PLT-G07).

Ported from DATS_Samay_Scheduler/backend/src/dats_samay/api/health.py (RULES R1.6).
live  = the process answers (the Docker HEALTHCHECK); it never touches the database.
ready = every readiness check passes (the compose healthcheck of `api`): MySQL reachable,
        Alembic revision == code head, Redis answers PING. 503 with the same body shape
        when any check fails.
"""

from __future__ import annotations

from collections.abc import Sequence
from http import HTTPStatus

from fastapi import APIRouter
from fastapi.responses import JSONResponse

from srs.app.readiness import ReadinessCheck, run_readiness
from srs_contracts.health import LiveResponse, ReadyResponse


def build_health_router(
    *, service: str, version: str, checks: Sequence[ReadinessCheck]
) -> APIRouter:
    """The health routes for one service identity and its readiness checks."""
    router = APIRouter(prefix="/health", tags=["health"])

    @router.get("/live", response_model=LiveResponse)
    async def live() -> LiveResponse:
        return LiveResponse(status="ok", service=service, version=version)

    @router.get(
        "/ready",
        response_model=ReadyResponse,
        responses={HTTPStatus.SERVICE_UNAVAILABLE.value: {"model": ReadyResponse}},
    )
    async def ready() -> JSONResponse:
        reports = await run_readiness(checks)
        all_ok = all(report.ok for report in reports.values())
        body = ReadyResponse(
            status="ready" if all_ok else "not_ready",
            service=service,
            version=version,
            checks=reports,
        )
        code = HTTPStatus.OK if all_ok else HTTPStatus.SERVICE_UNAVAILABLE
        return JSONResponse(body.model_dump(mode="json"), status_code=code.value)

    return router
