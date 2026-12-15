"""scripts/compose_ports.py: the jq-free parser behind scripts/check_ports.sh (P00-R1-F01)."""

from __future__ import annotations

import json
import subprocess
import sys

from tests.golden.conftest import REPO_ROOT

SCRIPT = REPO_ROOT / "scripts" / "compose_ports.py"
TIMEOUT_S = 10


def run(stdin: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(  # noqa: S603 -- fixed argv, interpreter of this venv
        [sys.executable, "-I", str(SCRIPT)],
        input=stdin,
        capture_output=True,
        text=True,
        check=False,
        timeout=TIMEOUT_S,
    )


def test_every_published_port_is_one_line_in_service_order() -> None:
    config = {
        "services": {
            "api": {
                "ports": [
                    {"host_ip": "127.0.0.1", "published": "28080", "protocol": "tcp", "target": 80},
                    {"published": "28090", "protocol": "udp", "target": 9},
                ]
            },
            "idle": {"image": "scratch"},
            "none": {"ports": None},
            "db": {"ports": [{"host_ip": "127.0.0.1", "published": "57306", "target": 3306}]},
        }
    }
    result = run(json.dumps(config))
    assert result.returncode == 0, result.stderr
    assert result.stdout.splitlines() == [
        "api 127.0.0.1 28080 tcp",
        "api - 28090 udp",
        "db 127.0.0.1 57306 tcp",
    ]


def test_a_config_without_services_prints_nothing() -> None:
    result = run("{}")
    assert (result.returncode, result.stdout) == (0, "")


def test_input_that_is_not_json_fails_with_a_message() -> None:
    result = run("not json")
    assert result.returncode == 1
    assert "is not the JSON of `docker compose config`" in result.stderr
