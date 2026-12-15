"""JSON logging: the R6.8 fields, UTC `ts` from the injected clock, secret redaction.

Ported in shape from DATS_Samay_Scheduler/backend/tests/unit/test_logging.py (RULES R1.6).
"""

from __future__ import annotations

import json
import logging

import pytest

from srs.core.clock import FakeClock
from srs.core.correlation import correlation_scope
from srs.core.logging import REDACTED, configure_logging, get_logger, redact

START_US = 1_793_786_400_123_456  # 2026-11-04T10:00:00.123456Z


def _configure() -> None:
    configure_logging(
        level="INFO", service="srs-test", version="abc1234", clock=FakeClock(START_US)
    )


def test_a_record_has_every_field_of_the_log_contract(capsys: pytest.CaptureFixture[str]) -> None:
    _configure()
    with correlation_scope("t-1"):
        get_logger("t").info("thing.happened", count=3)
    record = json.loads(capsys.readouterr().out)
    assert record == {
        "ts": "2026-11-04T10:00:00.123456Z",
        "level": "info",
        "event": "thing.happened",
        "service": "srs-test",
        "version": "abc1234",
        "corr_id": "t-1",
        "count": 3,
    }


def test_secret_looking_keys_are_masked_at_any_depth(capsys: pytest.CaptureFixture[str]) -> None:
    _configure()
    fields = {"db_password": "hunter2", "nested": {"api_key": "k", "user": "u"}}
    get_logger("t").info("login", **fields)
    record = json.loads(capsys.readouterr().out)
    assert record["db_password"] == REDACTED
    assert record["nested"] == {"api_key": REDACTED, "user": "u"}
    assert "hunter2" not in json.dumps(record)


def test_redact_walks_lists_and_leaves_other_values() -> None:
    assert redact([{"token": "t"}, 5, "x"]) == [{"token": REDACTED}, 5, "x"]


def test_standard_library_loggers_share_the_json_pipeline(
    capsys: pytest.CaptureFixture[str],
) -> None:
    _configure()
    logging.getLogger("celery.worker").warning("worker started")
    record = json.loads(capsys.readouterr().out)
    assert (record["event"], record["level"], record["service"]) == (
        "worker started",
        "warning",
        "srs-test",
    )
