"""PLT-G08: every srs-built image runs as uid 10001 and has a HEALTHCHECK (DEC-012).

Golden source: loop_dev_plan/golden_tests/GT_PLATFORM.md (PLT-G08). DEC-012 scopes "every image"
to the images this repository builds (api, migrate and the placeholder services share one;
planner, rtcore, hwsim and the console join it in later phases). mysql and redis are third party
and run as their own non-root users. The static test reads the Dockerfile; the integration test
inspects the image the running stack uses and runs `id -u` in it.
"""

from __future__ import annotations

import json
import re
import subprocess

import pytest
from tests.golden.conftest import REPO_ROOT
from tests.stack_support import compose, head_sha

pytestmark = pytest.mark.gate("PLT-G08")

DOCKERFILE = REPO_ROOT / "infra" / "docker" / "service.Dockerfile"
UID = "10001"
TIMEOUT_S = 25


def test_the_dockerfile_drops_to_uid_10001_and_declares_a_healthcheck() -> None:
    lines = [
        line.strip()
        for line in DOCKERFILE.read_text("utf-8").splitlines()
        if not line.lstrip().startswith("#")
    ]
    users = [line for line in lines if line.startswith("USER ")]
    assert users, "no USER instruction"
    assert re.fullmatch(rf"USER {UID}(:{UID})?", users[-1]), users[-1]
    assert any(line.startswith("HEALTHCHECK ") for line in lines)
    assert not any(line.startswith("HEALTHCHECK NONE") for line in lines)


def built_images() -> list[str]:
    """The image tags of every compose service that has a `build:` section."""
    result = compose("--profile", "*", "config", "--format", "json")
    assert result.returncode == 0, result.stderr
    services = json.loads(result.stdout)["services"]
    return sorted({svc["image"] for svc in services.values() if "build" in svc})


@pytest.mark.integration
def test_every_built_image_runs_as_uid_10001_with_a_healthcheck() -> None:
    images = built_images()
    assert images == [f"srs-api:{head_sha()}"]
    for image in images:
        inspected = subprocess.run(  # noqa: S603 -- fixed argv
            ["docker", "image", "inspect", image],  # noqa: S607 -- docker from PATH
            capture_output=True,
            text=True,
            check=False,
            timeout=TIMEOUT_S,
        )
        assert inspected.returncode == 0, f"{image} is not built: run `make up`"
        config = json.loads(inspected.stdout)[0]["Config"]
        assert config["User"].split(":")[0] == UID, image
        assert config["Healthcheck"]["Test"][0] == "CMD", image
        ran = subprocess.run(  # noqa: S603 -- fixed argv
            ["docker", "run", "--rm", "--entrypoint", "id", image, "-u"],  # noqa: S607 -- docker from PATH
            capture_output=True,
            text=True,
            check=False,
            timeout=TIMEOUT_S,
        )
        assert ran.stdout.strip() == UID, ran.stderr
