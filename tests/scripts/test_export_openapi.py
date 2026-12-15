"""scripts/export_openapi.py: write, check, drift and usage exit codes."""

from __future__ import annotations

import json
from pathlib import Path

from scripts import export_openapi
from scripts.export_openapi import EXIT_DRIFT, EXIT_OK, EXIT_USAGE


def test_write_then_check_is_clean_and_deterministic(tmp_path: Path) -> None:
    target = tmp_path / "openapi.json"
    assert export_openapi.main(["--output", str(target)]) == EXIT_OK
    first = target.read_text("utf-8")
    assert first.endswith("\n")
    assert json.loads(first)["paths"].keys() >= {"/health/live", "/health/ready"}
    assert export_openapi.main(["--check", "--output", str(target)]) == EXIT_OK
    assert export_openapi.main(["--output", str(target)]) == EXIT_OK
    assert target.read_text("utf-8") == first


def test_a_changed_or_missing_snapshot_is_drift(tmp_path: Path) -> None:
    target = tmp_path / "openapi.json"
    assert export_openapi.main(["--check", "--output", str(target)]) == EXIT_DRIFT
    target.write_text("{}\n", encoding="utf-8")
    assert export_openapi.main(["--check", "--output", str(target)]) == EXIT_DRIFT


def test_bad_arguments_are_a_usage_error() -> None:
    assert export_openapi.main(["--bogus"]) == EXIT_USAGE
    assert export_openapi.main(["--output"]) == EXIT_USAGE
