"""PLT-G09: every published host port binds 127.0.0.1 and is one of RULES R6; none is forbidden.

Golden source: loop_dev_plan/golden_tests/GT_PLATFORM.md (PLT-G09). `scripts/check_ports.sh`
resolves `docker compose config` for the base file and each override. The planted compose files
are written to tmp_path, so the repository is untouched. The `--free` tests are ported from
DATS_Samay_Scheduler/tests/scripts/test_check_ports.py (RULES R1.6).
"""

from __future__ import annotations

import socket
import subprocess
from pathlib import Path

import pytest
from tests.golden.conftest import REPO_ROOT

pytestmark = pytest.mark.gate("PLT-G09")

SCRIPT = REPO_ROOT / "scripts" / "check_ports.sh"
TIMEOUT_S = 25
LOCALHOST = "127.0.0.1"
FORBIDDEN = (5432, 6379, 3000, 3306, 8000, 8001, 8002, 8003, 8004, 55432, 18080, 18090, 18091)
EXIT_OK, EXIT_PROBLEM, EXIT_USAGE = 0, 1, 2


def run_script(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(  # noqa: S603 -- fixed argv
        [str(SCRIPT), *args],
        capture_output=True,
        text=True,
        check=False,
        timeout=TIMEOUT_S,
        cwd=REPO_ROOT,
        env={"PATH": "/usr/local/bin:/usr/bin:/bin", "HOME": str(Path.home())},
    )


def planted(
    tmp_path: Path, port_line: str, override: str | None = None
) -> subprocess.CompletedProcess[str]:
    """Run the static check on a one-service compose file publishing `port_line`."""
    compose = (
        f'name: planted\nservices:\n  web:\n    image: scratch\n    ports:\n      - "{port_line}"\n'
    )
    (tmp_path / "docker-compose.yml").write_text(compose, encoding="utf-8")
    if override is not None:
        (tmp_path / "docker-compose.prod.yml").write_text(override, encoding="utf-8")
    return run_script("--dir", str(tmp_path))


def test_the_static_check_does_not_need_jq(tmp_path: Path) -> None:
    """A `jq` that always fails sits first on PATH: the check must not call it (P00-R1-F01)."""
    shim_dir = tmp_path / "bin"
    shim_dir.mkdir()
    shim = shim_dir / "jq"
    shim.write_text("#!/bin/sh\necho 'jq was called' >&2\nexit 127\n", encoding="utf-8")
    shim.chmod(0o755)
    env = {"PATH": f"{shim_dir}:/usr/local/bin:/usr/bin:/bin", "HOME": str(Path.home())}
    result = subprocess.run(  # noqa: S603 -- fixed argv
        [str(SCRIPT)],
        capture_output=True,
        text=True,
        check=False,
        timeout=TIMEOUT_S,
        cwd=REPO_ROOT,
        env=env,
    )
    assert result.returncode == EXIT_OK, result.stderr
    assert "jq was called" not in result.stderr


def listening_socket() -> tuple[socket.socket, int]:
    sock = socket.socket()
    sock.bind((LOCALHOST, 0))
    sock.listen()
    return sock, int(sock.getsockname()[1])


def test_the_repository_compose_files_pass() -> None:
    result = run_script()
    assert result.returncode == EXIT_OK, result.stderr
    assert "all on 127.0.0.1 and in RULES R6" in result.stdout


@pytest.mark.parametrize("port", [28080, 57306, 58379, 29080, 28090])
def test_an_allowed_port_on_loopback_passes(tmp_path: Path, port: int) -> None:
    result = planted(tmp_path, f"127.0.0.1:{port}:80")
    assert result.returncode == EXIT_OK, result.stderr


def test_a_port_on_every_interface_fails(tmp_path: Path) -> None:
    result = planted(tmp_path, "0.0.0.0:28080:80")
    assert result.returncode == EXIT_PROBLEM
    assert "web publishes 28080/tcp on '0.0.0.0'" in result.stderr


def test_a_port_without_host_ip_fails(tmp_path: Path) -> None:
    result = planted(tmp_path, "28080:80")
    assert result.returncode == EXIT_PROBLEM
    assert "every interface" in result.stderr


@pytest.mark.parametrize("port", FORBIDDEN)
def test_every_forbidden_port_fails(tmp_path: Path, port: int) -> None:
    result = planted(tmp_path, f"127.0.0.1:{port}:80")
    assert result.returncode == EXIT_PROBLEM
    assert f"uses port {port}, which is taken on this machine" in result.stderr


def test_a_port_outside_the_r6_list_fails(tmp_path: Path) -> None:
    result = planted(tmp_path, "127.0.0.1:29999:80")
    assert result.returncode == EXIT_PROBLEM
    assert "port 29999, which is not in the RULES R6 list" in result.stderr


def test_a_bad_override_is_caught_too(tmp_path: Path) -> None:
    override = 'services:\n  web:\n    ports:\n      - "0.0.0.0:28081:80"\n'
    result = planted(tmp_path, "127.0.0.1:28080:80", override)
    assert result.returncode == EXIT_PROBLEM
    assert "prod: web publishes 28081/tcp" in result.stderr


def test_a_missing_compose_file_is_a_usage_error(tmp_path: Path) -> None:
    assert run_script("--dir", str(tmp_path)).returncode == EXIT_USAGE


def test_unknown_arguments_are_a_usage_error() -> None:
    assert run_script("--nope").returncode == EXIT_USAGE
    assert run_script("--free").returncode == EXIT_USAGE


def test_a_port_in_use_fails_and_names_the_port() -> None:
    sock, port = listening_socket()
    with sock:
        result = run_script("--free", str(port))
    assert result.returncode == EXIT_PROBLEM
    assert f"port {port} is already in use" in result.stderr


def test_a_port_that_became_free_passes() -> None:
    sock, port = listening_socket()
    sock.close()
    result = run_script("--free", str(port))
    assert result.returncode == EXIT_OK, result.stderr
    assert f"free: {port}" in result.stdout


def test_free_refuses_the_ports_taken_by_other_services() -> None:
    result = run_script("--free", "6379", "8000")
    assert result.returncode == EXIT_PROBLEM
    assert "port 6379 is taken on this machine" in result.stderr
    assert "port 8000 is taken on this machine" in result.stderr


def test_free_rejects_a_bad_port_number() -> None:
    for bad in ("abc", "0", "70000"):
        assert run_script("--free", bad).returncode == EXIT_USAGE, bad
