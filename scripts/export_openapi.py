"""Generate or check the committed OpenAPI snapshot `contracts/openapi.json` (PLT-G16).

Ported from DATS_Samay_Scheduler/scripts/export_openapi.py (RULES R1.6), renamed for srs.

The schema comes from `create_app()` with placeholder settings, so no database or secret is
needed and the output is the same on every machine: sorted keys, two-space indent, UTF-8, one
trailing newline. The console and any other client are generated or checked against this file.

Usage:
    uv run --frozen python -I scripts/export_openapi.py            write contracts/openapi.json
    uv run --frozen python -I scripts/export_openapi.py --check    exit 1 if the file differs
    ... --output PATH                                              use PATH instead of the default
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

from pydantic import SecretStr

from srs.core.settings import Settings
from srs.main import create_app

DEFAULT_OUTPUT = Path(__file__).resolve().parents[1] / "contracts" / "openapi.json"
JSON_INDENT = 2
EXIT_OK, EXIT_DRIFT, EXIT_USAGE = 0, 1, 2
OUTPUT_ARGUMENT_COUNT = 2  # `--output` and its value
PLACEHOLDER = "openapi-export"  # never used to connect: the engine is created lazily


def build_schema() -> dict[str, Any]:
    """The OpenAPI document of the real application factory."""
    settings = Settings(
        db_name=PLACEHOLDER,
        db_user=PLACEHOLDER,
        db_password=SecretStr(PLACEHOLDER),
        git_sha=PLACEHOLDER,
    )
    schema: dict[str, Any] = create_app(settings, checks=[]).openapi()
    return schema


def render(schema: dict[str, Any]) -> str:
    """Canonical text form of a schema: stable under key order, ends with a newline."""
    return json.dumps(schema, indent=JSON_INDENT, sort_keys=True, ensure_ascii=False) + "\n"


def parse_arguments(argv: list[str]) -> tuple[bool, Path] | None:
    """`(check, output)` or None for bad usage."""
    args = list(argv)
    check = "--check" in args
    if check:
        args.remove("--check")
    if not args:
        return check, DEFAULT_OUTPUT
    if len(args) == OUTPUT_ARGUMENT_COUNT and args[0] == "--output":
        return check, Path(args[1])
    return None


def main(argv: list[str]) -> int:
    parsed = parse_arguments(argv)
    if parsed is None:
        print(__doc__)
        return EXIT_USAGE
    check, output = parsed
    text = render(build_schema())
    if not check:
        output.write_text(text, encoding="utf-8")
        print(f"export_openapi: wrote {output}")
        return EXIT_OK
    current = output.read_text(encoding="utf-8") if output.is_file() else None
    if current == text:
        print(f"export_openapi: {output} is up to date")
        return EXIT_OK
    print(f"export_openapi: {output} differs from create_app(); run `make openapi` and commit it")
    return EXIT_DRIFT


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
