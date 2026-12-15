"""PLT-G05 / PLT-G07 against the running stack: the api is healthy and reports the right build.

Usage: python3 -I scripts/check_stack_health.py [--timeout-s N]
Environment: API_HOST_PORT (default 28080), GIT_SHA (the expected `version`; `make` exports it).
Polls `/health/ready` until it answers 200 (PLT-G05: within 90 s), then checks that
`/health/live` reports `version` == GIT_SHA and that the migrations check shows the database at
the code head. Prints the two bodies and exits 1, with the reason, otherwise.
"""

from __future__ import annotations

import json
import os
import sys
import time
import urllib.error
import urllib.request
from http import HTTPStatus
from typing import Any

OK = HTTPStatus.OK.value
DEFAULT_PORT = "28080"  # ADR 0001; the system-test stack passes 29080
DEFAULT_TIMEOUT_S = 90  # PLT-G05
POLL_INTERVAL_S = 2
REQUEST_TIMEOUT_S = 3


def fetch(url: str) -> tuple[int, dict[str, Any]]:
    """(status, JSON body); (0, {}) when nothing answers or the body is not JSON."""
    try:
        with urllib.request.urlopen(url, timeout=REQUEST_TIMEOUT_S) as response:  # noqa: S310 -- fixed http URL
            return int(response.status), dict(json.loads(response.read()))
    except urllib.error.HTTPError as error:
        try:
            return error.code, dict(json.loads(error.read()))
        except ValueError:
            return error.code, {}
    except (OSError, ValueError):
        return 0, {}


def wait_ready(base: str, timeout_s: float) -> tuple[int, dict[str, Any]]:
    deadline = time.monotonic() + timeout_s
    status, body = fetch(f"{base}/health/ready")
    while status != OK and time.monotonic() < deadline:
        time.sleep(POLL_INTERVAL_S)
        status, body = fetch(f"{base}/health/ready")
    return status, body


def problems_of(
    expected_sha: str, live: tuple[int, dict[str, Any]], ready: tuple[int, dict[str, Any]]
) -> list[str]:
    found = []
    if live[0] != OK or live[1].get("version") != expected_sha:
        found.append(
            f"/health/live: {live[0]} version={live[1].get('version')!r} != {expected_sha!r}"
        )
    if ready[0] != OK:
        found.append(f"/health/ready: {ready[0]} (not ready)")
    migrations = ready[1].get("checks", {}).get("migrations", {}).get("detail", {})
    if not migrations.get("head") or migrations.get("revision") != migrations.get("head"):
        found.append(f"migrations: database is not at the code head: {migrations}")
    return found


def main(argv: list[str]) -> int:
    timeout_s = (
        float(argv[argv.index("--timeout-s") + 1]) if "--timeout-s" in argv else DEFAULT_TIMEOUT_S
    )
    base = f"http://127.0.0.1:{os.environ.get('API_HOST_PORT') or DEFAULT_PORT}"
    ready = wait_ready(base, timeout_s)
    live = fetch(f"{base}/health/live")
    print(f"live  {live[0]} {json.dumps(live[1], sort_keys=True)}")
    print(f"ready {ready[0]} {json.dumps(ready[1], sort_keys=True)}")
    found = problems_of(os.environ.get("GIT_SHA", "unknown"), live, ready)
    for problem in found:
        print(f"check_stack_health: {problem}")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
