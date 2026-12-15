"""The Celery application skeleton for Tier 1 (DEC-010): Redis broker and result backend.

Ported from the shape of Sutra `fast-scheduler-service/src/celery_app.py` (read-only source):
app name, JSON serializer and a beat-schedule dict. Not ported: the Asia/Kolkata timezone
(RULES R4.1: UTC only), the host / port environment reads (settings now), and every task and
schedule entry (P07 adds `tier1.plan_cycle`; rtcore is never a Celery task, DEC-010). No
credential of that file was copied (DEC-008).

The configuration is read lazily, on first use, so importing this module needs no environment:
`celery -A srs.core.celery_app:app worker` builds `Settings()` only when it starts.
"""

from __future__ import annotations

from typing import Any

from celery import Celery

from srs.core.settings import Settings

CELERY_APP_NAME = "srs"


def celery_config(settings: Settings) -> dict[str, Any]:
    """The Celery configuration for `settings`: Redis transport, JSON only, UTC."""
    return {
        "broker_url": settings.redis_url,
        "result_backend": settings.redis_url,
        "task_serializer": "json",
        "result_serializer": "json",
        "accept_content": ["json"],
        "timezone": "UTC",
        "enable_utc": True,
        "beat_schedule": {},  # empty until P07 registers tier1.plan_cycle
        "broker_connection_retry_on_startup": True,
    }


def create_celery_app(settings: Settings | None = None) -> Celery:
    """A Celery app wired to `settings` (default: read `SRS_*` lazily on first use)."""
    celery = Celery(CELERY_APP_NAME, set_as_current=False)
    if settings is not None:
        celery.conf.update(celery_config(settings))
    else:
        celery.add_defaults(lambda: celery_config(Settings()))
    return celery


app = create_celery_app()
