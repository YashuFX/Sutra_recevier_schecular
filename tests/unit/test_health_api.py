"""`/health/live`, `/health/ready` and `/metrics` through the real ASGI stack, no database.

Ported in shape from DATS_Samay_Scheduler/backend/tests/unit/test_health_api.py (RULES R1.6).
"""

from __future__ import annotations

from collections.abc import Callable

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from prometheus_client.parser import text_string_to_metric_families

from srs.core.clock import FakeClock
from srs.core.settings import Settings
from srs.main import create_app
from srs_contracts.health import LiveResponse, ReadyResponse

from .conftest import StaticCheck

MakeApp = Callable[..., FastAPI]
MakeCheck = Callable[..., StaticCheck]


def test_live_reports_service_and_version(client: TestClient) -> None:
    response = client.get("/health/live")
    assert response.status_code == 200
    body = LiveResponse.model_validate(response.json())
    assert (body.status, body.service, body.version) == ("ok", "srs-api", "abc1234")


def test_live_does_not_depend_on_any_check(make_app: MakeApp, static_check: MakeCheck) -> None:
    with TestClient(make_app(checks=[static_check("db", ok=False)])) as client:
        assert client.get("/health/live").status_code == 200


def test_ready_is_200_when_every_check_passes(make_app: MakeApp, static_check: MakeCheck) -> None:
    with TestClient(make_app(checks=[static_check("a"), static_check("b")])) as client:
        response = client.get("/health/ready")
    body = ReadyResponse.model_validate(response.json())
    assert response.status_code == 200
    assert body.status == "ready"
    assert list(body.checks) == ["a", "b"]


def test_ready_is_503_with_the_same_body_when_a_check_fails(
    make_app: MakeApp, static_check: MakeCheck
) -> None:
    app = make_app(checks=[static_check("a"), static_check("migrations", ok=False)])
    with TestClient(app) as client:
        response = client.get("/health/ready")
    body = ReadyResponse.model_validate(response.json())
    assert response.status_code == 503
    assert body.status == "not_ready"
    assert [name for name, report in body.checks.items() if not report.ok] == ["migrations"]


def test_default_checks_report_missing_services_without_raising(
    make_settings: Callable[..., Settings], clock: FakeClock
) -> None:
    with TestClient(create_app(make_settings(), clock=clock)) as client:
        response = client.get("/health/ready")
    body = ReadyResponse.model_validate(response.json())
    assert response.status_code == 503
    assert list(body.checks) == ["database", "migrations", "redis"]
    assert body.checks["database"].ok is False
    assert body.checks["database"].detail["error"] == "ConnectionRefusedError"
    assert body.checks["redis"].ok is False
    assert body.checks["redis"].detail["error"] == "ConnectionError"
    # no alembic.ini in the unit-test working directory: nothing to compare against yet
    assert body.checks["migrations"].ok is True
    assert body.checks["migrations"].detail == {"head": None, "revision": None}


def test_metrics_expose_build_info_and_count_requests(client: TestClient) -> None:
    client.get("/health/live")
    response = client.get("/metrics")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/plain")
    families = {family.name: family for family in text_string_to_metric_families(response.text)}
    info = families["srs_build_info"].samples[0]
    assert (info.labels, info.value) == ({"version": "abc1234"}, 1)
    counts = {
        (s.labels["route"], s.labels["status"]): s.value
        for s in families["srs_http_request_seconds"].samples
        if s.name.endswith("_count")
    }
    assert counts[("/health/live", "200")] == 1


def test_metrics_route_is_not_in_the_openapi_schema(client: TestClient) -> None:
    paths = client.get("/openapi.json").json()["paths"]
    assert "/metrics" not in paths
    assert {"/health/live", "/health/ready"} <= paths.keys()


@pytest.mark.parametrize("path", ["/health/live", "/metrics"])
def test_every_response_carries_a_request_id_and_nosniff(client: TestClient, path: str) -> None:
    response = client.get(path, headers={"X-Request-ID": "t-1"})
    assert response.headers["X-Request-ID"] == "t-1"
    assert response.headers["X-Content-Type-Options"] == "nosniff"
