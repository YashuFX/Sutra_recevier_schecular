"""Custom import-linter contract that the built-in types cannot express.

Ported from DATS_Samay_Scheduler/scripts/importlinter_contracts.py (RULES R1.6); the PyQt
`forbidden_external_submodule` contract was dropped (no Qt console here).

* `allowed_external_imports` (RULES A1): an allow-list, not a deny-list. The source modules
  may import only the standard library, their own top-level package and the listed external
  packages, so a package nobody thought to ban (scipy, requests, dateutil) is refused too.

Registered in `.importlinter` as `contract_types = <type>: scripts.importlinter_contracts.<Class>`.
import-linter puts the working directory on sys.path, so run lint-imports from the repo root.
"""

from __future__ import annotations

import ast
import importlib.util
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import cast

import grimp
from importlinter import Contract, ContractCheck, fields, output


@dataclass(frozen=True, slots=True)
class Violation:
    importer: str
    line_number: int
    imported: str


def imported_names(tree: ast.AST) -> list[tuple[int, str]]:
    """Every dotted name an `import` / `from ... import` statement brings in, with its line."""
    found: list[tuple[int, str]] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found.extend((node.lineno, alias.name) for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            found.append((node.lineno, node.module))
            found.extend((node.lineno, f"{node.module}.{alias.name}") for alias in node.names)
    return found


def module_imports(module: str) -> list[tuple[int, str]]:
    """Parse a graph module's source file and return its imports (line, dotted name)."""
    spec = importlib.util.find_spec(module)
    if spec is None or spec.origin is None:
        raise ValueError(f"Module '{module}' has no source file.")
    tree = ast.parse(Path(spec.origin).read_text(encoding="utf-8"), filename=spec.origin)
    return imported_names(tree)


def not_allowed_violations(module: str, allowed_top_level: frozenset[str]) -> list[Violation]:
    """Imports whose top-level package is neither stdlib nor in `allowed_top_level`."""
    return [
        Violation(module, line_number, name)
        for line_number, name in module_imports(module)
        if name.split(".")[0] not in allowed_top_level
    ]


def descendants_and_self(graph: grimp.ImportGraph, source: str) -> list[str]:
    if source not in graph.modules:
        raise ValueError(f"Module '{source}' does not exist.")
    return sorted({source} | graph.find_descendants(source))


def render_violations(check: ContractCheck) -> None:
    for violation in cast("list[Violation]", check.metadata["violations"]):
        output.print_error(
            f"{violation.importer}:{violation.line_number} imports {violation.imported}",
            bold=False,
        )


class AllowedExternalImportsContract(Contract):
    """source_modules (and descendants) import only stdlib, their own package, allowed_external."""

    type_name = "allowed_external_imports"

    source_modules = fields.ListField(subfield=fields.StringField())
    allowed_external = fields.ListField(subfield=fields.StringField())

    def check(self, graph: grimp.ImportGraph, verbose: bool) -> ContractCheck:
        allowed = frozenset(cast("list[str]", self.allowed_external))
        violations: list[Violation] = []
        for source in cast("list[str]", self.source_modules):
            allowed_here = allowed | {source.split(".")[0]} | sys.stdlib_module_names
            for module in descendants_and_self(graph, source):
                violations.extend(not_allowed_violations(module, frozenset(allowed_here)))
        return ContractCheck(kept=not violations, metadata={"violations": violations})

    def render_broken_contract(self, check: ContractCheck) -> None:
        render_violations(check)
