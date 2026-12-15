"""PLT-G16: `contracts/openapi.json` equals the spec generated from `create_app()`.

Golden source: loop_dev_plan/golden_tests/GT_PLATFORM.md (PLT-G16): "`contracts/openapi.json`
equals the generated spec". Ported from DATS_Samay_Scheduler/tests/golden/
test_GT-BE2-02_openapi_snapshot.py (RULES R1.6). The snapshot is written by `make openapi`; a
change to any route or DTO must update it in the same commit.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

pytestmark = pytest.mark.gate("PLT-G16")

REPO_ROOT = Path(__file__).resolve().parents[2]
SNAPSHOT = REPO_ROOT / "contracts" / "openapi.json"
EXPORT_SCRIPT = REPO_ROOT / "scripts" / "export_openapi.py"
CHECK_TIMEOUT_S = 25


def breaking_changes(old: dict[str, Any], new: dict[str, Any]) -> list[str]:
    """Removed endpoints, methods and schema properties between two documents."""
    found: list[str] = []
    for path, methods in old["paths"].items():
        found += [
            f"removed {method.upper()} {path}"
            for method in methods
            if method not in new["paths"].get(path, {})
        ]
    new_schemas = new.get("components", {}).get("schemas", {})
    for name, schema in old.get("components", {}).get("schemas", {}).items():
        new_props = new_schemas.get(name, {}).get("properties", {})
        found += [f"removed {name}.{p}" for p in schema.get("properties", {}) if p not in new_props]
    return found


def _generated() -> dict[str, Any]:
    from scripts.export_openapi import build_schema

    return build_schema()


def test_the_generated_schema_equals_the_snapshot() -> None:
    assert _generated() == json.loads(SNAPSHOT.read_text("utf-8"))


def test_the_snapshot_is_the_canonical_rendering() -> None:
    from scripts.export_openapi import render

    assert SNAPSHOT.read_text("utf-8") == render(_generated())


def test_the_export_script_check_passes_on_the_committed_snapshot() -> None:
    result = subprocess.run(  # noqa: S603 -- fixed argv, this interpreter
        [sys.executable, "-I", str(EXPORT_SCRIPT), "--check"],
        capture_output=True,
        text=True,
        check=False,
        timeout=CHECK_TIMEOUT_S,
    )
    assert result.returncode == 0, result.stdout + result.stderr


def test_a_removed_endpoint_or_field_is_reported_as_breaking() -> None:
    snapshot = json.loads(SNAPSHOT.read_text("utf-8"))
    assert breaking_changes(snapshot, snapshot) == []
    cut = json.loads(SNAPSHOT.read_text("utf-8"))
    del cut["paths"]["/health/live"]
    del cut["components"]["schemas"]["LiveResponse"]["properties"]["version"]
    report = breaking_changes(snapshot, cut)
    assert "removed GET /health/live" in report
    assert "removed LiveResponse.version" in report
