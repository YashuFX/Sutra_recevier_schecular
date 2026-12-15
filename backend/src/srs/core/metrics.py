"""Prometheus metrics: the minimum set for P00 (RULES R6.8; more arrive with their phases).

Ported from DATS_Samay_Scheduler/backend/src/dats_samay/core/metrics.py (RULES R1.6).
Each `Metrics` owns its registry, so tests and repeated `create_app()` calls never collide on
the process-global default registry. Gauges that mirror live state are refreshed by callbacks
right before an exposition is rendered.
"""

from __future__ import annotations

from collections.abc import Callable

from prometheus_client import CollectorRegistry, Gauge, Histogram, generate_latest
from prometheus_client.exposition import CONTENT_TYPE_LATEST

# ASSUMPTION: bucket bounds in seconds cover a 5 ms health probe up to a 10 s slow request.
HTTP_BUCKETS_S = (0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0)
METRICS_CONTENT_TYPE = CONTENT_TYPE_LATEST


class Metrics:
    """All metric instruments of the backend, on a private registry."""

    def __init__(self, *, version: str) -> None:
        self.registry = CollectorRegistry(auto_describe=True)
        self._refreshers: list[Callable[[], None]] = []
        self.http_request_seconds = Histogram(
            "srs_http_request_seconds",
            "HTTP request duration in seconds.",
            ["route", "method", "status"],
            buckets=HTTP_BUCKETS_S,
            registry=self.registry,
        )
        self.build_info = Gauge(
            "srs_build_info",
            "Build identity; the value is always 1.",
            ["version"],
            registry=self.registry,
        )
        self.build_info.labels(version=version).set(1)

    def add_refresher(self, refresh: Callable[[], None]) -> None:
        """Run `refresh` before every exposition (for gauges that mirror live state)."""
        self._refreshers.append(refresh)

    def render(self) -> bytes:
        """The Prometheus text exposition, after refreshing live gauges."""
        for refresh in self._refreshers:
            refresh()
        return generate_latest(self.registry)
