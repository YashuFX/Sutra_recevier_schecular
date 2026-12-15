"""Correlation id, request logging, request metrics and the last-resort 500 (RULES R3.6, R6.8).

Ported from DATS_Samay_Scheduler/backend/src/dats_samay/api/middleware.py (RULES R1.6).

A pure ASGI middleware (not `BaseHTTPMiddleware`) so the context variable reaches the route
handlers and every log line of the request carries the same `corr_id`.
"""

from __future__ import annotations

from http import HTTPStatus

from starlette.datastructures import Headers, MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from srs.api.problem import INTERNAL_ERROR_CODE, PROBLEM_CONTENT_TYPE, problem_body
from srs.core.clock import Clock
from srs.core.correlation import REQUEST_ID_HEADER, accept_or_generate, correlation_scope
from srs.core.logging import get_logger
from srs.core.metrics import Metrics

_NS_PER_S = 1_000_000_000
_NS_PER_MS = 1_000_000
_UNMATCHED_ROUTE = "unmatched"
# Probes and scrapes run every few seconds; they are logged at DEBUG to keep INFO readable.
# Tokens, plans and audit data are never cached by a browser or a proxy.
_NO_STORE_PREFIX = "/api/"
_QUIET_PREFIXES = ("/health/", "/metrics")

log = get_logger(__name__)


class CorrelationMiddleware:
    def __init__(self, app: ASGIApp, *, metrics: Metrics, clock: Clock) -> None:
        self._app = app
        self._metrics = metrics
        self._clock = clock

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self._app(scope, receive, send)
            return
        corr_id = accept_or_generate(Headers(scope=scope).get(REQUEST_ID_HEADER))
        with correlation_scope(corr_id):
            await self._handle(scope, receive, send, corr_id)

    async def _handle(self, scope: Scope, receive: Receive, send: Send, corr_id: str) -> None:
        started_ns = self._clock.monotonic_ns()
        status = HTTPStatus.INTERNAL_SERVER_ERROR.value
        response_started = False

        async def send_with_id(message: Message) -> None:
            nonlocal status, response_started
            if message["type"] == "http.response.start":
                response_started = True
                status = message["status"]
                message.setdefault("headers", [])
                headers = MutableHeaders(scope=message)
                headers[REQUEST_ID_HEADER] = corr_id
                headers.setdefault("X-Content-Type-Options", "nosniff")
                if scope["path"].startswith(_NO_STORE_PREFIX):
                    headers.setdefault("Cache-Control", "no-store")
            await send(message)

        try:
            await self._app(scope, receive, send_with_id)
        except Exception:
            log.exception("http.unhandled_error", path=scope["path"])
            if response_started:
                raise
            status = HTTPStatus.INTERNAL_SERVER_ERROR.value
            await self._send_problem(send, corr_id)
        finally:
            self._record(scope, status, self._clock.monotonic_ns() - started_ns)

    @staticmethod
    async def _send_problem(send: Send, corr_id: str) -> None:
        body = problem_body(
            status=HTTPStatus.INTERNAL_SERVER_ERROR, code=INTERNAL_ERROR_CODE, corr_id=corr_id
        )
        headers = [
            (b"content-type", PROBLEM_CONTENT_TYPE.encode()),
            (b"content-length", str(len(body)).encode()),
            (REQUEST_ID_HEADER.lower().encode(), corr_id.encode()),
            (b"x-content-type-options", b"nosniff"),
            (b"cache-control", b"no-store"),
        ]
        await send(
            {
                "type": "http.response.start",
                "status": HTTPStatus.INTERNAL_SERVER_ERROR.value,
                "headers": headers,
            }
        )
        await send({"type": "http.response.body", "body": body})

    def _record(self, scope: Scope, status: int, duration_ns: int) -> None:
        route = getattr(scope.get("route"), "path", _UNMATCHED_ROUTE)
        method = scope["method"]
        self._metrics.http_request_seconds.labels(
            route=route, method=method, status=str(status)
        ).observe(duration_ns / _NS_PER_S)
        emit = log.debug if scope["path"].startswith(_QUIET_PREFIXES) else log.info
        emit(
            "http.request",
            method=method,
            path=scope["path"],
            route=route,
            status=status,
            duration_ms=duration_ns // _NS_PER_MS,
        )
