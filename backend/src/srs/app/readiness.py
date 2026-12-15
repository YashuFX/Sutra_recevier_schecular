"""Readiness: the port every check implements, and the use case that runs them all.

Ported from DATS_Samay_Scheduler/backend/src/dats_samay/app/readiness.py (RULES R1.6), minus the
time-quality check (it returns with the clock-sync work). A check reports on one dependency
(database, migrations, Redis). `/health/ready` is the answer of all checks together; the api
layer only renders it (it never imports an adapter, A3).
"""

from __future__ import annotations

import asyncio
from collections.abc import Sequence
from typing import Protocol

from srs_contracts.health import CheckReport


class ReadinessCheck(Protocol):
    """Port: one named readiness check. Expected failures return `ok=False`, they do not raise."""

    name: str

    async def check(self) -> CheckReport: ...


async def run_readiness(checks: Sequence[ReadinessCheck]) -> dict[str, CheckReport]:
    """Run all checks concurrently; the result keeps the order the checks were given in."""
    reports = await asyncio.gather(*(check.check() for check in checks))
    return {check.name: report for check, report in zip(checks, reports, strict=True)}
