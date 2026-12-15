"""Helpers for the tests that look at the running srs compose stack (integration and system).

Plain module (not a conftest) so tests can import it by name. The stack is the one `.env`
selects: compose reads `.env` itself, and the API port is read from the process environment
(`make` exports it) or from `.env`, as scripts/check_stack_health.py does.
"""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path
from typing import Any

from tests.db_support import REPO_ROOT

DEFAULT_API_PORT = "28080"  # ADR 0001; the system-test stack passes 29080
GIT_TIMEOUT_S = 25
COMPOSE_TIMEOUT_S = 300  # the 90 s health wait of PLT-G05 plus an image build on a cold cache


def dot_env(root: Path = REPO_ROOT) -> dict[str, str]:
    """KEY=VALUE pairs of `root/.env` (comments and blank lines skipped); {} when it is absent."""
    path = root / ".env"
    if not path.is_file():
        return {}
    pairs = (
        line.split("=", 1)
        for line in path.read_text("utf-8").splitlines()
        if "=" in line and not line.lstrip().startswith("#")
    )
    return {key.strip(): value.strip() for key, value in pairs}


def head_sha(root: Path = REPO_ROOT) -> str:
    """`git rev-parse --short HEAD`: the version /health/live must report (PLT-G07)."""
    result = subprocess.run(
        ["git", "rev-parse", "--short", "HEAD"],  # noqa: S607 -- git from PATH is the project tool
        cwd=root,
        capture_output=True,
        text=True,
        check=True,
        timeout=GIT_TIMEOUT_S,
    )
    return result.stdout.strip()


def api_base(root: Path = REPO_ROOT) -> str:
    port = os.environ.get("API_HOST_PORT") or dot_env(root).get("API_HOST_PORT", DEFAULT_API_PORT)
    return f"http://127.0.0.1:{port}"


def compose(
    *args: str, root: Path = REPO_ROOT, timeout_s: int = COMPOSE_TIMEOUT_S
) -> subprocess.CompletedProcess[str]:
    """`docker compose <args>` in `root` with the build identity of HEAD (like `make`)."""
    env = {**os.environ, "GIT_SHA": os.environ.get("GIT_SHA") or head_sha(root)}
    return subprocess.run(  # noqa: S603 -- fixed argv
        ["docker", "compose", *args],  # noqa: S607 -- docker from PATH is the project tool
        cwd=root,
        env=env,
        capture_output=True,
        text=True,
        check=False,
        timeout=timeout_s,
    )


def service_states(root: Path = REPO_ROOT) -> dict[str, dict[str, Any]]:
    """{service: {State, Health, ExitCode}} of every container of the project, running or not."""
    result = compose("ps", "--all", "--format", "json", root=root)
    rows = [json.loads(line) for line in result.stdout.splitlines() if line.strip()]
    return {row["Service"]: row for row in rows}
