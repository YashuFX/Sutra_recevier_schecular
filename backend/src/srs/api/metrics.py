"""`GET /metrics`: Prometheus text exposition (RULES R6.8)."""

from __future__ import annotations

from fastapi import APIRouter, Response

from srs.core.metrics import METRICS_CONTENT_TYPE, Metrics


def build_metrics_router(metrics: Metrics) -> APIRouter:
    router = APIRouter(tags=["observability"])

    @router.get("/metrics", include_in_schema=False)
    async def scrape() -> Response:
        return Response(content=metrics.render(), media_type=METRICS_CONTENT_TYPE)

    return router
