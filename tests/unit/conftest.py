"""Shared fixtures for the backend unit tests.

Ported in shape from DATS_Samay_Scheduler/backend/tests/conftest.py (RULES R1.6).

No live database or Redis: readiness branches are driven by fakes, and the default checks are
pointed at a port nothing listens on.
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Iterator, Sequence

import pytest
import structlog
from fastapi import FastAPI
from fastapi.testclient import TestClient

from srs.app.readiness import ReadinessCheck
from srs.core.clock import FakeClock
from srs.core.settings import Settings
from srs.main import create_app
from srs_contracts.health import CheckReport

UNREACHABLE_PORT = 1  # nothing listens here, so a connect fails fast (never a real server)
START_US = 1_793_786_400_123_456  # 2026-11-04T10:00:00.123456Z


class StaticCheck:
    """A readiness check with a fixed answer."""

    def __init__(self, name: str, *, ok: bool) -> None:
        self.name = name
        self._ok = ok

    async def check(self) -> CheckReport:
        return CheckReport(ok=self._ok, detail={"static": True})


@pytest.fixture(autouse=True)
def restore_logging() -> Iterator[None]:
    """create_app() reconfigures process-wide logging; put it back after every test."""
    root = logging.getLogger()
    handlers, level = list(root.handlers), root.level
    yield
    root.handlers, root.level = handlers, level
    structlog.reset_defaults()


@pytest.fixture
def make_settings() -> Callable[..., Settings]:
    def build(**overrides: object) -> Settings:
        values: dict[str, object] = {
            "db_user": "test",
            "db_password": "pw-not-a-real-secret",
            "db_host": "127.0.0.1",
            "db_port": UNREACHABLE_PORT,
            "redis_host": "127.0.0.1",
            "redis_port": UNREACHABLE_PORT,
            "git_sha": "abc1234",
            "log_level": "DEBUG",
        }
        values.update(overrides)
        return Settings.model_validate(values)

    return build


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock(START_US)


@pytest.fixture
def make_app(
    make_settings: Callable[..., Settings],
    clock: FakeClock,
    static_check: Callable[..., StaticCheck],
) -> Callable[..., FastAPI]:
    def build(checks: Sequence[ReadinessCheck] | None = None) -> FastAPI:
        return create_app(
            make_settings(), clock=clock, checks=[static_check("a")] if checks is None else checks
        )

    return build


@pytest.fixture
def static_check() -> Callable[..., StaticCheck]:
    def build(name: str, *, ok: bool = True) -> StaticCheck:
        return StaticCheck(name, ok=ok)

    return build


@pytest.fixture
def client(make_app: Callable[..., FastAPI]) -> Iterator[TestClient]:
    with TestClient(make_app()) as test_client:
        yield test_client
