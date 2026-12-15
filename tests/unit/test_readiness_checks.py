"""The MySQL, migration and Redis readiness checks, each branch, with fakes and a stub server.

Ported in shape from DATS_Samay_Scheduler/backend/tests/unit/test_db_readiness.py (RULES R1.6).
"""

from __future__ import annotations

import asyncio
import re
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, cast

import pytest
from sqlalchemy.exc import OperationalError
from sqlalchemy.ext.asyncio import AsyncEngine

from srs.adapters.bus.readiness import RedisCheck
from srs.adapters.db.engine import create_engine
from srs.adapters.db.readiness import DatabaseCheck, MigrationCheck, code_head_revision, error_name
from srs.app.readiness import ReadinessCheck, run_readiness
from srs.core.settings import Settings

TIMEOUT_S = 1
HEAD = "0001"


class _Result:
    def __init__(self, row: tuple[str] | None) -> None:
        self._row = row

    def first(self) -> tuple[str] | None:
        return self._row


class _Connection:
    def __init__(self, engine: _FakeEngine) -> None:
        self._engine = engine

    async def execute(self, _statement: object) -> _Result:
        if self._engine.error is not None:
            raise self._engine.error
        return _Result(self._engine.row)


class _FakeEngine:
    """Just enough of AsyncEngine for the checks: `connect()` and one `execute()`."""

    def __init__(self, *, row: tuple[str] | None = None, error: Exception | None = None) -> None:
        self.row = row
        self.error = error

    @asynccontextmanager
    async def connect(self) -> AsyncIterator[_Connection]:
        yield _Connection(self)


def _engine(*, row: tuple[str] | None = None, error: Exception | None = None) -> AsyncEngine:
    return cast("AsyncEngine", _FakeEngine(row=row, error=error))


def _alembic_dir(root: Path, *, revision: str | None) -> Path:
    versions = root / "migrations" / "versions"
    versions.mkdir(parents=True)
    (root / "migrations" / "script.py.mako").write_text("", encoding="utf-8")
    if revision is not None:
        (versions / f"{revision}_baseline.py").write_text(
            f'revision = "{revision}"\ndown_revision = None\n', encoding="utf-8"
        )
    ini = root / "alembic.ini"
    ini.write_text(f"[alembic]\nscript_location = {root / 'migrations'}\n", encoding="utf-8")
    return ini


def test_database_check_passes_when_select_one_works() -> None:
    report = asyncio.run(DatabaseCheck(_engine(), timeout_s=TIMEOUT_S).check())
    assert (report.ok, report.detail) == (True, {})


def test_database_check_reports_a_failing_database_by_error_name() -> None:
    failure = OperationalError("SELECT 1", {}, ConnectionResetError("gone"))
    report = asyncio.run(DatabaseCheck(_engine(error=failure), timeout_s=TIMEOUT_S).check())
    assert report.ok is False
    assert report.detail == {"error": "ConnectionResetError"}


def test_database_check_against_a_closed_port_reports_refused(
    make_settings: Callable[..., Settings],
) -> None:
    check = DatabaseCheck(create_engine(make_settings()), timeout_s=TIMEOUT_S)
    report = asyncio.run(check.check())
    assert (report.ok, report.detail) == (False, {"error": "ConnectionRefusedError"})


def test_no_alembic_ini_means_no_head_and_a_ready_check(tmp_path: Path) -> None:
    assert code_head_revision(tmp_path / "alembic.ini") is None
    check = MigrationCheck(_engine(), alembic_ini=tmp_path / "alembic.ini", timeout_s=TIMEOUT_S)
    report = asyncio.run(check.check())
    assert (report.ok, report.detail) == (True, {"head": None, "revision": None})


def test_an_alembic_ini_without_a_revision_has_no_head(tmp_path: Path) -> None:
    ini = _alembic_dir(tmp_path, revision=None)
    assert code_head_revision(ini) is None


@pytest.mark.parametrize(
    ("row", "ok", "revision"),
    [((HEAD,), True, HEAD), (("0000",), False, "0000"), (None, False, None)],
)
def test_migration_check_compares_the_database_revision_with_the_code_head(
    tmp_path: Path, row: tuple[str] | None, ok: bool, revision: str | None
) -> None:
    ini = _alembic_dir(tmp_path, revision=HEAD)
    check = MigrationCheck(_engine(row=row), alembic_ini=ini, timeout_s=TIMEOUT_S)
    report = asyncio.run(check.check())
    assert (report.ok, report.detail) == (ok, {"revision": revision, "head": HEAD})


def test_migration_check_reports_a_missing_alembic_table_as_not_ready(tmp_path: Path) -> None:
    ini = _alembic_dir(tmp_path, revision=HEAD)
    failure = OperationalError("SELECT", {}, RuntimeError("no alembic_version"))
    check = MigrationCheck(_engine(error=failure), alembic_ini=ini, timeout_s=TIMEOUT_S)
    report = asyncio.run(check.check())
    assert (report.ok, report.detail["head"]) == (False, HEAD)
    assert report.detail["error"] == "RuntimeError"


def test_error_name_prefers_the_chained_cause_then_the_driver_error_then_itself() -> None:
    driver = RuntimeError("driver")
    driver.__cause__ = ConnectionResetError("os")
    assert error_name(OperationalError("S", {}, driver)) == "ConnectionResetError"
    assert error_name(OperationalError("S", {}, RuntimeError("x"))) == "RuntimeError"
    assert error_name(ValueError("plain")) == "ValueError"


def test_redis_check_reports_a_closed_port() -> None:
    report = asyncio.run(RedisCheck("redis://127.0.0.1:1/0", timeout_s=TIMEOUT_S).check())
    assert (report.ok, report.detail) == (False, {"error": "ConnectionError"})


async def _pong_server(
    answer: bytes,
) -> tuple[asyncio.Server, int]:
    """A stub that answers every RESP command (CLIENT SETINFO, PING) with `answer`."""

    async def serve(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        try:
            while data := await reader.read(4096):
                commands = len(re.findall(rb"(?m)^\*\d+\r$", data))
                writer.write(answer * commands)
                await writer.drain()
        finally:
            writer.close()

    server = await asyncio.start_server(serve, "127.0.0.1", 0)
    return server, cast("Any", server.sockets[0].getsockname())[1]


async def _check_against(answer: bytes) -> tuple[bool, dict[str, object]]:
    server, port = await _pong_server(answer)
    async with server:
        report = await RedisCheck(f"redis://127.0.0.1:{port}/0", timeout_s=TIMEOUT_S).check()
    return report.ok, dict(report.detail)


def test_redis_check_passes_when_the_server_answers_ping() -> None:
    assert asyncio.run(_check_against(b"+PONG\r\n")) == (True, {})


def test_redis_check_reports_a_server_that_refuses() -> None:
    ok, detail = asyncio.run(_check_against(b"-ERR denied\r\n"))
    assert ok is False
    assert detail["error"] in {"ResponseError", "AuthenticationError"}


def test_run_readiness_keeps_the_order_of_the_checks(
    tmp_path: Path, make_settings: Callable[..., Settings]
) -> None:
    ini = tmp_path / "alembic.ini"
    checks: list[ReadinessCheck] = [
        DatabaseCheck(_engine(), timeout_s=TIMEOUT_S),
        MigrationCheck(_engine(), alembic_ini=ini, timeout_s=TIMEOUT_S),
    ]
    reports = asyncio.run(run_readiness(checks))
    assert list(reports) == ["database", "migrations"]
