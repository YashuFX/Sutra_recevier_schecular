"""Health and readiness DTOs (`GET /health/live`, `GET /health/ready`).

Ported from DATS_Samay_Scheduler/contracts/src/dats_contracts/health.py (RULES R1.6). The console
and the clean-clone gate parse these bodies, so they live in the shared contract package rather
than next to the route.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict

# A check detail value stays a JSON scalar so the body is flat, stable and easy to diff.
DetailValue = str | int | bool | None


class _Dto(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class LiveResponse(_Dto):
    """The process answers. `version` is the git short sha baked into the image (PLT-G18)."""

    status: Literal["ok"]
    service: str
    version: str


class CheckReport(_Dto):
    """One readiness check: pass/fail plus a few scalar facts for the operator."""

    ok: bool
    detail: dict[str, DetailValue]


class ReadyResponse(_Dto):
    """All readiness checks. HTTP 200 when `status` is `ready`, 503 when `not_ready`."""

    status: Literal["ready", "not_ready"]
    service: str
    version: str
    checks: dict[str, CheckReport]
