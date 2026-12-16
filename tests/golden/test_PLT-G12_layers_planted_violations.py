"""PLT-G12: lint-imports passes A1-A6, and each planted violation breaks its contract.

Golden source: loop_dev_plan/golden_tests/GT_PLATFORM.md (PLT-G12): "`lint-imports` passes
A1-A6; the planted violations (domain -> sqlalchemy, tier1 -> icd, api -> socket) fail".
Ported from DATS_Samay_Scheduler/tests/golden/test_GT-BE2-29_planted_violation.py (RULES R1.6).
D4 (P01, ADR 0004 / DEC-010) adds "rtcore is never Celery": direct and indirect planted imports of
celery / kombu / billiard / srs.core.celery_app from rtcore_main and adapters.hw must break it.
The "planted" modules are written into a throwaway copy of the sources in tmp_path, so the
repository is untouched.
"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

import pytest
from tests.golden.conftest import REPO_ROOT

if TYPE_CHECKING:
    from tests.golden.conftest import LintRunner

pytestmark = pytest.mark.gate("PLT-G12")

EXIT_KEPT, EXIT_BROKEN = 0, 1
ALLOW = "a1-domain-allow-list"
PURE = "a1-domain-pure"
TIER1 = "a1-tier1-isolated"
ICD = "a1-icd-isolated"
ORBIT = "a4-orbit"
HW_ONLY = "a4-hw-adapter-protected"
SOCKETS = "a4-sockets"
ROOT = "a5-composition-root"
RTCORE = "rtcore-never-celery"

# (module to create, relative to the copied src dir; its source; contract id that must break)
PLANTS = [
    # The three named by PLT-G12.
    ("srs/domain/planted.py", "import sqlalchemy\n", ALLOW),
    ("srs/domain/tier1/planted.py", "import srs.domain.icd\n", TIER1),
    ("srs/api/planted.py", "import socket\n", SOCKETS),
    # A1: the domain allow-list refuses packages nobody thought to ban, and other layers.
    ("srs/domain/planted.py", "import fastapi\n", ALLOW),
    ("srs/domain/planted.py", "import pydantic\n", ALLOW),
    ("srs/domain/planted.py", "import scipy\n", ALLOW),
    ("srs/domain/planted.py", "from scipy import signal\n", ALLOW),
    ("srs/domain/planted.py", "import numpy\nimport pytz\n", ALLOW),
    ("srs/domain/planted.py", "import skyfield\n", ALLOW),
    # P02 T0: the new srs.domain.orbit package is held to the same allow-list (A1) and to A4.
    ("srs/domain/orbit/planted.py", "import skyfield\n", ALLOW),
    ("srs/domain/orbit/planted.py", "import sgp4\n", ALLOW),
    ("srs/domain/orbit/planted.py", "import skyfield\n", ORBIT),
    ("srs/domain/orbit/planted.py", "import sgp4\n", ORBIT),
    ("srs/domain/planted.py", "import srs_contracts\n", PURE),
    ("srs/domain/planted.py", "import srs.core\n", PURE),
    ("srs/domain/planted.py", "from srs import adapters\n", PURE),
    ("srs/domain/tier1/planted.py", "import srs.domain.tier2\n", TIER1),
    ("srs/domain/tier1/planted.py", "from srs.domain import compiler\n", TIER1),
    # P05 D9: the ICD package never imports the compiler, Tier 1 / 2 or the orbit geometry.
    ("srs/domain/icd/planted.py", "import srs.domain.compiler\n", ICD),
    ("srs/domain/icd/planted.py", "import srs.domain.tier2\n", ICD),
    ("srs/domain/icd/planted.py", "from srs.domain import tier1\n", ICD),
    ("srs/domain/icd/planted.py", "import srs.domain.orbit.radar\n", ICD),
    # A2 / A3.
    ("srs/app/planted.py", "from srs.adapters import db\n", "a2-app"),
    ("srs/app/planted.py", "import sqlalchemy\n", "a2-app"),
    ("srs/app/planted.py", "import celery\n", "a2-app"),
    ("srs/api/planted.py", "import srs.adapters.db\n", "a3-api"),
    ("srs/api/planted.py", "import sqlalchemy\n", "a3-api"),
    # A4: only adapters.orbit imports Skyfield / sgp4; a new adapters package is not exempt.
    ("srs/app/planted.py", "import skyfield\n", ORBIT),
    ("srs/adapters/db/planted.py", "import skyfield\n", ORBIT),
    ("srs/adapters/newthing/__init__.py", "import sgp4\n", ORBIT),
    ("srs_hwsim/planted.py", "import skyfield\n", ORBIT),
    ("srs/misc.py", "import sgp4\n", ORBIT),
    # A4: only adapters.hw (and srs_hwsim) open sockets; only rtcore imports adapters.hw.
    ("srs/core/planted.py", "import socket\n", SOCKETS),
    ("srs/adapters/db/planted.py", "import socketserver\n", SOCKETS),
    ("srs/adapters/newthing/__init__.py", "import socket\n", SOCKETS),
    ("srs/adapters/newthing/__init__.py", "import srs_hwsim\n", SOCKETS),
    ("srs/services/planner_main.py", "import srs_hwsim\n", SOCKETS),
    ("srs/api/planted.py", "import srs.adapters.hw\n", HW_ONLY),
    ("srs/adapters/db/planted.py", "from srs.adapters import hw\n", HW_ONLY),
    ("srs/services/planner_main.py", "import srs.adapters.hw\n", HW_ONLY),
    # A5: nothing imports a composition root.
    ("srs/app/planted.py", "import srs.services\n", ROOT),
    ("srs/api/planted.py", "from srs import services\n", ROOT),
    # D4 (ADR 0004 / DEC-010): the real-time sources are never Celery, directly.
    ("srs/services/rtcore_main.py", "import celery\n", RTCORE),
    ("srs/services/rtcore_main.py", "from celery import Celery\n", RTCORE),
    ("srs/services/rtcore_main.py", "import kombu\n", RTCORE),
    ("srs/services/rtcore_main.py", "import billiard\n", RTCORE),
    ("srs/services/rtcore_main.py", "import srs.core.celery_app\n", RTCORE),
    ("srs/adapters/hw/planted.py", "import celery\n", RTCORE),
    ("srs/adapters/hw/planted.py", "import kombu\n", RTCORE),
    ("srs/adapters/hw/planted.py", "import billiard\n", RTCORE),
    ("srs/adapters/hw/planted.py", "from srs.core import celery_app\n", RTCORE),
    # The layer order, and the exhaustive layers contract.
    ("srs/core/planted.py", "import srs.app\n", "layers"),
    ("srs/domain/planted.py", "import srs.core\n", "layers"),
    ("srs/misc.py", "import srs.domain\n", "layers"),
    # Contracts never depend on the backend.
    ("srs_contracts/planted.py", "import srs.domain\n", "contracts-independent"),
]

# Allowed imports: each must leave every contract kept.
ALLOWED = [
    ("srs/domain/planted.py", "import numpy\n"),
    ("srs/domain/planted.py", "import numpy as np\nfrom numpy import float64\n"),
    ("srs/domain/planted.py", "import datetime\nimport dataclasses\nimport typing\n"),
    ("srs/domain/planted.py", "from __future__ import annotations\n"),
    ("srs/domain/planted.py", "from srs.domain import planted_peer\n"),
    ("srs/domain/planted.py", "from . import planted_peer\n"),
    ("srs/domain/tier2/planted.py", "import srs.domain.tier1\n"),
    # P05 D9: the compiler may import the ICD, the orbit geometry and the Tier 2 values.
    (
        "srs/domain/compiler/planted.py",
        "import srs.domain.icd\nimport srs.domain.orbit\nimport srs.domain.tier2\n",
    ),
    ("srs/domain/icd/planted.py", "import srs.domain.errors\nimport struct\nimport hashlib\n"),
    ("srs/adapters/orbit/planted.py", "import sgp4\n"),
    ("srs/adapters/orbit/planted.py", "import skyfield\n"),
    ("srs/domain/orbit/planted.py", "import numpy as np\nimport math\n"),
    ("srs/adapters/hw/planted.py", "import socket\nimport socketserver\nimport srs_hwsim\n"),
    ("srs/services/rtcore_main.py", "import srs.adapters.hw\nimport srs.api\n"),
    ("srs/services/planner_main.py", "import srs.app\nimport srs.adapters.db\n"),
    ("srs/api/planted.py", "import srs_contracts\nimport srs.app\n"),
    ("srs/app/planted.py", "import srs.domain\nimport srs.core\n"),
    # D4: Tier 1 may use Celery; so may any adapter that no real-time source imports.
    ("srs/services/planner_main.py", "import celery\nimport srs.core.celery_app\n"),
    ("srs/adapters/bus/planted.py", "import celery\nimport kombu\n"),
]

# D4, indirect chains: {module: source}. The real-time source imports a clean-looking module
# that reaches Celery one or two hops later; the contract must still break.
INDIRECT_CHAINS = {
    "rtcore_main -> adapters.bus -> celery": {
        "srs/adapters/bus/planted.py": "import celery\n",
        "srs/services/rtcore_main.py": "import srs.adapters.bus.planted\n",
    },
    "rtcore_main -> adapters.bus -> core.celery_app": {
        "srs/adapters/bus/planted.py": "import srs.core.celery_app\n",
        "srs/services/rtcore_main.py": "import srs.adapters.bus.planted\n",
    },
    "adapters.hw -> adapters.bus -> kombu": {
        "srs/adapters/bus/planted.py": "import kombu\n",
        "srs/adapters/hw/planted.py": "import srs.adapters.bus.planted\n",
    },
    "rtcore_main -> adapters.db -> adapters.bus -> billiard": {
        "srs/adapters/bus/planted.py": "import billiard\n",
        "srs/adapters/db/planted.py": "import srs.adapters.bus.planted\n",
        "srs/services/rtcore_main.py": "import srs.adapters.db.planted\n",
    },
}


def plant(src_root: Path, relative_module: str, source: str) -> None:
    module = src_root / relative_module
    module.parent.mkdir(parents=True, exist_ok=True)
    module.write_text(f'"""Planted violation (PLT-G12)."""\n\n{source}', encoding="utf-8")


def plant_domain_tree(src_root: Path) -> None:
    """A domain peer module that the allowed plants import."""
    plant(src_root, "srs/domain/planted_peer.py", "import numpy\n")


def test_the_repository_itself_keeps_every_contract(lint_imports: LintRunner) -> None:
    returncode, output = lint_imports(REPO_ROOT, None)
    assert returncode == EXIT_KEPT, output


def test_unplanted_copy_passes(workspace_copy: Path, lint_imports: LintRunner) -> None:
    plant_domain_tree(workspace_copy)
    returncode, output = lint_imports(workspace_copy.parent, workspace_copy)
    assert returncode == EXIT_KEPT, output


@pytest.mark.parametrize(("relative_module", "source", "contract_id"), PLANTS)
def test_each_planted_violation_breaks_its_contract(
    workspace_copy: Path,
    lint_imports: LintRunner,
    contracts: dict[str, str],
    relative_module: str,
    source: str,
    contract_id: str,
) -> None:
    plant_domain_tree(workspace_copy)
    plant(workspace_copy, relative_module, source)
    returncode, output = lint_imports(workspace_copy.parent, workspace_copy)
    assert returncode == EXIT_BROKEN, output
    assert f"{contracts[contract_id]} BROKEN" in output, output


@pytest.mark.parametrize(("relative_module", "source"), ALLOWED)
def test_allowed_imports_keep_every_contract(
    workspace_copy: Path, lint_imports: LintRunner, relative_module: str, source: str
) -> None:
    plant_domain_tree(workspace_copy)
    plant(workspace_copy, relative_module, source)
    returncode, output = lint_imports(workspace_copy.parent, workspace_copy)
    assert returncode == EXIT_KEPT, output


def test_allow_list_names_the_offending_import(
    workspace_copy: Path, lint_imports: LintRunner, contracts: dict[str, str]
) -> None:
    plant_domain_tree(workspace_copy)
    plant(workspace_copy, "srs/domain/planted.py", "import numpy\nimport scipy\n")
    returncode, output = lint_imports(workspace_copy.parent, workspace_copy)
    assert returncode == EXIT_BROKEN, output
    assert f"{contracts[ALLOW]} BROKEN" in output
    assert "srs.domain.planted:4 imports scipy" in output
    assert "imports numpy" not in output


def test_new_toplevel_module_with_skyfield_and_socket_breaks_three_contracts(
    workspace_copy: Path, lint_imports: LintRunner, contracts: dict[str, str]
) -> None:
    plant(workspace_copy, "srs/misc.py", "import skyfield\nimport socket\n")
    returncode, output = lint_imports(workspace_copy.parent, workspace_copy)
    assert returncode == EXIT_BROKEN, output
    for contract_id in ("layers", ORBIT, SOCKETS):
        assert f"{contracts[contract_id]} BROKEN" in output, (contract_id, output)


@pytest.mark.parametrize("chain", INDIRECT_CHAINS, ids=list(INDIRECT_CHAINS))
def test_an_indirect_celery_import_breaks_rtcore_never_celery(
    workspace_copy: Path, lint_imports: LintRunner, contracts: dict[str, str], chain: str
) -> None:
    plant_domain_tree(workspace_copy)
    for relative_module, source in INDIRECT_CHAINS[chain].items():
        plant(workspace_copy, relative_module, source)
    returncode, output = lint_imports(workspace_copy.parent, workspace_copy)
    assert returncode == EXIT_BROKEN, output
    assert f"{contracts[RTCORE]} BROKEN" in output, output


@pytest.mark.parametrize(
    ("library", "importers"),
    [("sgp4", ("sgp4_teme.py",)), ("skyfield", ("timescale.py", "skyfield_propagator.py"))],
)
def test_an_unused_orbit_ignore_line_is_an_error(
    workspace_copy: Path, lint_imports: LintRunner, library: str, importers: tuple[str, ...]
) -> None:
    """P02 T0/T2: alerting is on, so an allowance cannot outlive the imports it excuses."""
    plant_domain_tree(workspace_copy)
    for name in importers:
        (workspace_copy / "srs" / "adapters" / "orbit" / name).unlink()
    returncode, output = lint_imports(workspace_copy.parent, workspace_copy)
    assert returncode == EXIT_BROKEN, output
    assert f"No matches for ignored import srs.adapters.orbit.** -> {library}" in output
