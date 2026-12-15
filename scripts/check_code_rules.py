"""Check the RULES that ruff and mypy cannot express (R3.3, R3.10).

Ported from DATS_Samay_Scheduler/scripts/check_code_rules.py (RULES R1.6), extended with the
function-length rule.
- R3.3: no Python module over 400 lines; no function or method over 40 lines (`def` line to the
  last line of the body); no `utils.py` / `helpers.py` / `misc.py`.
- R3.10: every TODO names a finding, gotcha or decision id:
  TODO(P04-R1-F03), TODO(FND-007), TODO(DEC-012).
- R3.5 (magic numbers) is enforced by ruff PLR2004 (pyproject.toml), not here.

Usage: python3 -I scripts/check_code_rules.py [paths...]
(default: the package dirs, scripts/ and tests/)
Exit code 1 on any violation. Part of `make gate-quick`.
"""

from __future__ import annotations

import ast
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DIRS = ("contracts", "backend", "hwsim", "console", "scripts", "tests")
MAX_MODULE_LINES = 400
MAX_FUNCTION_LINES = 40
BANNED_MODULE_NAMES = {"utils.py", "helpers.py", "misc.py"}
SKIP_PARTS = {".venv", "migrations", "__pycache__", "build", "dist", "node_modules"}
TODO_ANY = re.compile(r"\bTODO\b")
TODO_OK = re.compile(r"\bTODO\((P\d{2}[a-z]?-R\d+-F\d{2}|FND-\d{3}|DEC-\d{3})\):")


def python_files(roots: list[Path]) -> list[Path]:
    files: list[Path] = []
    for root in roots:
        if root.is_file() and root.suffix == ".py":
            files.append(root)
        elif root.is_dir():
            files.extend(p for p in root.rglob("*.py") if not SKIP_PARTS & set(p.parts))
    return sorted(files)


def long_functions(path: Path, source: str) -> list[str]:
    """One message per function or method longer than MAX_FUNCTION_LINES."""
    found = []
    for node in ast.walk(ast.parse(source, filename=str(path))):
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            length = (node.end_lineno or node.lineno) - node.lineno + 1
            if length > MAX_FUNCTION_LINES:
                found.append(
                    f"{path}:{node.lineno}: {node.name}() has {length} lines > "
                    f"{MAX_FUNCTION_LINES} (RULES R3.3)"
                )
    return found


def violations(path: Path) -> list[str]:
    source = path.read_text(encoding="utf-8")
    lines = source.splitlines()
    found = []
    if path.name in BANNED_MODULE_NAMES:
        found.append(f"{path}: module name is banned (RULES R3.3)")
    if len(lines) > MAX_MODULE_LINES:
        found.append(f"{path}: {len(lines)} lines > {MAX_MODULE_LINES} (RULES R3.3)")
    found += long_functions(path, source)
    for number, line in enumerate(lines, start=1):
        if TODO_ANY.search(line) and not TODO_OK.search(line) and path.name != Path(__file__).name:
            found.append(f"{path}:{number}: TODO without an id (RULES R3.10)")
    return found


def main(argv: list[str]) -> int:
    roots = [Path(a) for a in argv] or [ROOT / d for d in DEFAULT_DIRS]
    problems = [v for f in python_files(roots) for v in violations(f)]
    for problem in problems:
        print(problem)
    print(f"check_code_rules: {len(problems)} violation(s)")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
