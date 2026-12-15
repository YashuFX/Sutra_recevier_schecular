"""check_stack_health: the live version, readiness and the migration head, against a stub api."""

from __future__ import annotations

import json
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Any, ClassVar

import pytest
from scripts import check_stack_health
from scripts.check_stack_health import OK

SHA = "abc1234"
UNAVAILABLE = 503
HEAD = {"revision": "0001", "head": "0001"}


def ready_body(detail: dict[str, Any]) -> dict[str, Any]:
    return {"status": "ready", "checks": {"migrations": {"ok": True, "detail": detail}}}


class Stub(BaseHTTPRequestHandler):
    live: ClassVar[dict[str, Any]] = {"status": "ok", "version": SHA}
    ready: ClassVar[tuple[int, dict[str, Any]]] = (OK, ready_body(HEAD))

    def do_GET(self) -> None:
        status, body = (OK, self.live) if self.path == "/health/live" else self.ready
        self.send_response(status)
        self.end_headers()
        self.wfile.write(json.dumps(body).encode())

    def log_message(self, format: str, *args: Any) -> None:
        return


@pytest.fixture
def api(monkeypatch: pytest.MonkeyPatch) -> Iterator[type[Stub]]:
    server = HTTPServer(("127.0.0.1", 0), Stub)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    monkeypatch.setenv("API_HOST_PORT", str(server.server_port))
    monkeypatch.setenv("GIT_SHA", SHA)
    yield Stub
    server.shutdown()
    server.server_close()
    thread.join()
    Stub.live = {"status": "ok", "version": SHA}
    Stub.ready = (OK, ready_body(HEAD))


def test_a_healthy_stack_at_the_right_build_and_head_passes(api: type[Stub]) -> None:
    assert check_stack_health.main(["--timeout-s", "1"]) == 0


def test_a_wrong_version_fails(api: type[Stub]) -> None:
    api.live = {"status": "ok", "version": "other"}
    assert check_stack_health.main(["--timeout-s", "1"]) == 1


def test_a_database_behind_the_head_fails(api: type[Stub]) -> None:
    api.ready = (OK, ready_body({"revision": None, "head": "0001"}))
    assert check_stack_health.main(["--timeout-s", "1"]) == 1


def test_an_unready_stack_fails_after_the_timeout(api: type[Stub]) -> None:
    api.ready = (UNAVAILABLE, {"status": "not_ready"})
    assert check_stack_health.main(["--timeout-s", "0"]) == 1


def test_nothing_listening_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("API_HOST_PORT", "1")
    assert check_stack_health.main(["--timeout-s", "0"]) == 1


def test_problems_of_names_every_failure() -> None:
    found = check_stack_health.problems_of(SHA, (0, {}), (UNAVAILABLE, {}))
    assert len(found) == 3
