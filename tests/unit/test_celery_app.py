"""The Celery app skeleton: Redis transport, JSON only, UTC, an empty beat schedule, no tasks."""

from __future__ import annotations

from collections.abc import Callable

import pytest

from srs.core.celery_app import CELERY_APP_NAME, app, celery_config, create_celery_app
from srs.core.settings import Settings


def test_configuration_uses_the_redis_url_json_and_utc(
    make_settings: Callable[..., Settings],
) -> None:
    settings = make_settings(redis_host="redis", redis_password="pw")  # noqa: S106 -- fixture value, not a secret
    celery = create_celery_app(settings)
    assert celery.main == CELERY_APP_NAME
    assert celery.conf.broker_url == celery.conf.result_backend == settings.redis_url
    assert celery.conf.task_serializer == celery.conf.result_serializer == "json"
    assert list(celery.conf.accept_content) == ["json"]
    assert (celery.conf.timezone, celery.conf.enable_utc) == ("UTC", True)
    assert celery.conf.beat_schedule == {}


def test_no_task_is_registered_yet(make_settings: Callable[..., Settings]) -> None:
    celery = create_celery_app(make_settings())
    celery.loader.import_default_modules()
    assert [name for name in celery.tasks if not name.startswith("celery.")] == []


def test_the_module_level_app_reads_its_settings_lazily(monkeypatch: pytest.MonkeyPatch) -> None:
    # importing srs.core.celery_app needed no environment; the first conf access builds Settings()
    monkeypatch.setenv("SRS_DB_USER", "srs_planner")
    monkeypatch.setenv("SRS_DB_PASSWORD", "pw")
    monkeypatch.setenv("SRS_REDIS_HOST", "redis")
    assert app.conf.broker_url == "redis://redis:6379/0"


def test_config_dict_is_plain_data(make_settings: Callable[..., Settings]) -> None:
    config = celery_config(make_settings())
    assert config["beat_schedule"] == {}
    assert config["timezone"] == "UTC"
