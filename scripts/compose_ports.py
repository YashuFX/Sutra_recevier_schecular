"""Print the published host ports of `docker compose config --format json` (read from stdin).

One line per published port: `service host_ip port protocol`, `-` when the compose file names no
host IP. Used by scripts/check_ports.sh (PLT-G09) so the gate needs no `jq` (P00-R1-F01).
Run it as `python3 -I scripts/compose_ports.py`.
"""

from __future__ import annotations

import json
import sys
from typing import Any

NO_HOST_IP = "-"
DEFAULT_PROTOCOL = "tcp"


def published_ports(config: dict[str, Any]) -> list[str]:
    """The `service host_ip port protocol` lines of a resolved compose config, service order."""
    lines: list[str] = []
    for service, spec in config.get("services", {}).items():
        for port in spec.get("ports") or []:
            lines.append(
                f"{service} {port.get('host_ip') or NO_HOST_IP} {port['published']} "
                f"{port.get('protocol') or DEFAULT_PROTOCOL}"
            )
    return lines


def main() -> int:
    try:
        config = json.load(sys.stdin)
    except json.JSONDecodeError as error:
        sys.stderr.write(
            f"compose_ports: stdin is not the JSON of `docker compose config`: {error}\n"
        )
        return 1
    for line in published_ports(config):
        sys.stdout.write(f"{line}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
