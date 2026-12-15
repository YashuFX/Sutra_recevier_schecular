"""PLT-G05: `make up` leaves db and redis healthy, migrate exited 0 and the api healthy in 90 s.

Golden source: loop_dev_plan/golden_tests/GT_PLATFORM.md (PLT-G05). The test runs the same
`docker compose up --detach --wait` as `make up` with the 90 s budget (a stack that is already up
answers at once) and then reads the container states. Integration: it needs Docker and uses the
stack `.env` selects (project `srs` for a developer, `srs_gate_<sha>` in the clean-clone gate).
"""

from __future__ import annotations

import pytest
from tests.stack_support import compose, service_states

pytestmark = [pytest.mark.gate("PLT-G05"), pytest.mark.integration]

UP_BUDGET_S = 90  # GT_PLATFORM.md PLT-G05


@pytest.fixture(scope="module")
def stack_up() -> None:
    result = compose("up", "--detach", "--wait", "--wait-timeout", str(UP_BUDGET_S))
    assert result.returncode == 0, result.stdout + result.stderr


@pytest.mark.usefixtures("stack_up")
def test_db_and_redis_and_api_are_healthy_and_migrate_exited_zero() -> None:
    states = service_states()
    for service in ("db", "redis", "api"):
        assert states[service]["State"] == "running", service
        assert states[service]["Health"] == "healthy", service
    assert states["migrate"]["State"] == "exited"
    assert states["migrate"]["ExitCode"] == 0
