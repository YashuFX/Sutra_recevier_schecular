"""Correlation middleware: id echo, log correlation, the last-resort 500, probe log levels.

Ported in shape from DATS_Samay_Scheduler/backend/tests/unit/test_middleware.py (RULES R1.6).
"""

from __future__ import annotations

import json
import uuid
from collections.abc import Callable

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from srs.api.problem import PROBLEM_CONTENT_TYPE
from srs.core.logging import get_logger

MakeApp = Callable[..., FastAPI]
log = get_logger("test.route")


def _app_with_routes(make_app: MakeApp) -> FastAPI:
    app = make_app()

    @app.get("/work")
    async def work() -> dict[str, str]:
        log.info("work.done")  # written inside the request: must carry its corr_id
        return {"ok": "yes"}

    @app.get("/boom")
    async def boom() -> None:
        raise RuntimeError("secret internals")

    return app


def _log_lines(capsys: pytest.CaptureFixture[str]) -> list[dict[str, object]]:
    return [json.loads(line) for line in capsys.readouterr().out.splitlines() if line]


def test_given_request_id_is_echoed_and_on_every_log_line_of_the_request(
    make_app: MakeApp, capsys: pytest.CaptureFixture[str]
) -> None:
    with TestClient(_app_with_routes(make_app)) as client:
        capsys.readouterr()
        response = client.get("/work", headers={"X-Request-ID": "t-1"})
    assert response.headers["X-Request-ID"] == "t-1"
    mine = [line for line in _log_lines(capsys) if line["event"] in {"work.done", "http.request"}]
    assert [line["event"] for line in mine] == ["work.done", "http.request"]
    assert {line["corr_id"] for line in mine} == {"t-1"}


def test_missing_or_hostile_request_id_is_replaced_by_a_uuid4(client: TestClient) -> None:
    generated = client.get("/health/live").headers["X-Request-ID"]
    assert uuid.UUID(generated).version == 4
    hostile = client.get("/health/live", headers={"X-Request-ID": "bad id"})
    assert hostile.headers["X-Request-ID"] != "bad id"
    assert generated != hostile.headers["X-Request-ID"]


def test_unhandled_error_is_a_problem_json_without_internals_and_is_logged(
    make_app: MakeApp, capsys: pytest.CaptureFixture[str]
) -> None:
    with TestClient(_app_with_routes(make_app), raise_server_exceptions=False) as client:
        capsys.readouterr()
        response = client.get("/boom", headers={"X-Request-ID": "t-9"})
    assert response.status_code == 500
    assert response.headers["content-type"] == PROBLEM_CONTENT_TYPE
    assert response.headers["X-Request-ID"] == "t-9"
    body = response.json()
    assert (body["code"], body["status"], body["corr_id"]) == ("INTERNAL", 500, "t-9")
    assert "secret internals" not in response.text
    assert "Traceback" not in response.text
    errors = [line for line in _log_lines(capsys) if line["event"] == "http.unhandled_error"]
    assert "RuntimeError: secret internals" in str(errors[0]["exception"])
    assert errors[0]["corr_id"] == "t-9"


def test_probes_log_at_debug_and_other_requests_at_info(
    make_app: MakeApp, capsys: pytest.CaptureFixture[str]
) -> None:
    with TestClient(_app_with_routes(make_app)) as client:
        capsys.readouterr()
        client.get("/health/live")
        client.get("/work")
    levels = {
        str(line["path"]): line["level"]
        for line in _log_lines(capsys)
        if line["event"] == "http.request"
    }
    assert levels == {"/health/live": "debug", "/work": "info"}
