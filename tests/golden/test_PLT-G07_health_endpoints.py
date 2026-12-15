"""PLT-G07: `/health/live` reports the build; `/health/ready` is 200 only when everything is.

Golden source: loop_dev_plan/golden_tests/GT_PLATFORM.md (PLT-G07): "`/health/live` -> 200 with
`version` == `git rev-parse --short HEAD`; `/health/ready` -> 200 only when MySQL is reachable at
the alembic head and Redis answers PING". The semantics are proved with the real app and fake
checks; the live test reads the running stack (integration).
"""

from __future__ import annotations

import json
import urllib.request
from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient
from tests.stack_support import api_base, head_sha

from srs.core.clock import FakeClock
from srs.core.settings import Settings
from srs.main import create_app
from srs_contracts.health import CheckReport

pytestmark = pytest.mark.gate("PLT-G07")

OK, NOT_READY = 200, 503
CHECKS = ("database", "migrations", "redis")
REQUEST_TIMEOUT_S = 5


class FixedCheck:
    def __init__(self, name: str, *, ok: bool) -> None:
        self.name = name
        self._ok = ok

    async def check(self) -> CheckReport:
        return CheckReport(ok=self._ok, detail={})


def client_with(failing: str | None) -> TestClient:
    settings = Settings.model_validate(
        {"db_user": "t", "db_password": "pw-not-a-real-secret", "git_sha": "abc1234"}
    )
    checks = [FixedCheck(name, ok=name != failing) for name in CHECKS]
    return TestClient(create_app(settings, clock=FakeClock(0), checks=checks))


@pytest.fixture
def healthy() -> Iterator[TestClient]:
    with client_with(None) as client:
        yield client


def test_live_reports_the_baked_in_version(healthy: TestClient) -> None:
    response = healthy.get("/health/live")
    assert response.status_code == OK
    assert response.json()["version"] == "abc1234"


def test_ready_is_200_when_database_migrations_and_redis_are_ok(healthy: TestClient) -> None:
    response = healthy.get("/health/ready")
    assert response.status_code == OK
    assert list(response.json()["checks"]) == list(CHECKS)


@pytest.mark.parametrize("failing", CHECKS)
def test_ready_is_503_when_any_one_of_the_three_fails(failing: str) -> None:
    with client_with(failing) as client:
        live = client.get("/health/live")
        ready = client.get("/health/ready")
    assert live.status_code == OK  # liveness never depends on the dependencies
    assert ready.status_code == NOT_READY
    assert ready.json()["checks"][failing]["ok"] is False


def fetch(path: str) -> tuple[int, dict[str, Any]]:
    url = f"{api_base()}{path}"
    try:
        with urllib.request.urlopen(url, timeout=REQUEST_TIMEOUT_S) as response:  # noqa: S310 -- fixed http URL
            return int(response.status), dict(json.loads(response.read()))
    except OSError as error:
        pytest.fail(f"{url} does not answer: run `make up` ({error})")


@pytest.mark.integration
def test_the_running_stack_reports_the_head_commit_and_is_ready_at_the_head() -> None:
    live_status, live = fetch("/health/live")
    ready_status, ready = fetch("/health/ready")
    assert live_status == OK
    assert live["version"] == head_sha()
    assert ready_status == OK
    assert all(ready["checks"][name]["ok"] for name in CHECKS)
    migrations = ready["checks"]["migrations"]["detail"]
    assert migrations["head"] is not None
    assert migrations["revision"] == migrations["head"]
