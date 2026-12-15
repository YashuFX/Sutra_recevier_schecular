"""Database and migration readiness checks (`/health/ready`, PLT-G07).

Ported from DATS_Samay_Scheduler/backend/src/dats_samay/adapters/db/readiness.py (RULES R1.6),
moved from asyncpg to asyncmy. Until the Alembic baseline exists (T7) there is no head, and the
migration check reports `ok` with `head: null` so a fresh skeleton can become ready; from the
first revision on it compares the database revision with the code head.
"""

from __future__ import annotations

import asyncio
from pathlib import Path

from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncEngine

from srs_contracts.health import CheckReport, DetailValue

# What a down or restarting database raises: wrapped driver errors, refused sockets and our own
# deadline (asyncio.timeout raises TimeoutError, a subclass of OSError).
_EXPECTED_FAILURES = (SQLAlchemyError, OSError)


def error_name(error: BaseException) -> str:
    """The class name of the root cause: SQLAlchemy wraps the driver's error (`orig`), which
    may itself chain the OS error that started it."""
    driver_error = getattr(error, "orig", None)
    cause = getattr(driver_error, "__cause__", None)
    return type(cause or driver_error or error).__name__


def code_head_revision(alembic_ini: Path) -> str | None:
    """The single head revision of the migration scripts shipped with this code.

    None when there is no `alembic.ini` or no revision yet (before T7 / in a bare image).
    """
    if not alembic_ini.is_file():
        return None
    script = ScriptDirectory.from_config(Config(str(alembic_ini)))
    return script.get_current_head()


class DatabaseCheck:
    """The database answers `SELECT 1` within the connect deadline."""

    name = "database"

    def __init__(self, engine: AsyncEngine, *, timeout_s: int) -> None:
        self._engine = engine
        self._timeout_s = timeout_s

    async def check(self) -> CheckReport:
        try:
            async with asyncio.timeout(self._timeout_s), self._engine.connect() as connection:
                await connection.execute(text("SELECT 1"))
        except _EXPECTED_FAILURES as error:
            return CheckReport(ok=False, detail={"error": error_name(error)})
        return CheckReport(ok=True, detail={})


class MigrationCheck:
    """The database is at the code's Alembic head, so schema and code agree."""

    name = "migrations"

    def __init__(self, engine: AsyncEngine, *, alembic_ini: Path, timeout_s: int) -> None:
        self._engine = engine
        self._alembic_ini = alembic_ini
        self._timeout_s = timeout_s

    async def check(self) -> CheckReport:
        head = code_head_revision(self._alembic_ini)
        if head is None:
            return CheckReport(ok=True, detail={"head": None, "revision": None})
        try:
            current = await self._current_revision()
        except _EXPECTED_FAILURES as error:
            detail: dict[str, DetailValue] = {"head": head, "error": error_name(error)}
            return CheckReport(ok=False, detail=detail)
        return CheckReport(ok=current == head, detail={"revision": current, "head": head})

    async def _current_revision(self) -> str | None:
        async with asyncio.timeout(self._timeout_s), self._engine.connect() as connection:
            result = await connection.execute(text("SELECT version_num FROM alembic_version"))
            row = result.first()
        return None if row is None else str(row[0])
