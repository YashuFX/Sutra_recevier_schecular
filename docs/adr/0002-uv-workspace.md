# ADR 0002: uv workspace, one lockfile, three packages

| Field | Value |
|---|---|
| Status | **ACCEPTED** (decided with ADR 0001; recorded when built, P00 T2) |
| Date | 2026-12-15 |
| Deciders | User (ADR 0001); Developer (this record) |

## Context

The repository holds three Python distributions that must be built, type-checked and deployed together:
- the shared API and WebSocket schemas (`contracts`);
- the scheduler, API and real-time services (`backend`);
- the board simulator (`hwsim`).

They must be installed with exactly the same dependency versions in development, in CI and in the Docker image. Samay already runs a uv workspace under the same gate, so the layout is ported, not invented.

## Decision

- **One uv workspace.** The root `pyproject.toml` lists the members and holds the shared tool configuration (ruff, mypy, pytest, coverage). Each member has its own `pyproject.toml` with its own dependencies.
- **One lockfile.** `uv.lock` at the root pins every package. `uv sync --frozen` is the only install command in development, CI and the image build; `uv lock --check` is a gate step and a pre-commit hook.
- **Three members**

  | Member | Import package | Path | May import |
  |---|---|---|---|
  | contracts | `srs_contracts` | `contracts/src/srs_contracts` | nothing of ours |
  | backend | `srs` | `backend/src/srs` | `srs_contracts` |
  | hwsim | `srs_hwsim` | `hwsim/src/srs_hwsim` | `srs_contracts` only (intent; see below) |

  The layers inside `srs` (`domain`, `app`, `adapters`, `api`, `core`, `services`) are enforced by import-linter contracts A1 to A6 (RULES R2). `hwsim` is separate so the simulator stands apart from the scheduler internals and shares only the wire contracts. Today import-linter forbids `srs_contracts` from importing `srs` or `srs_hwsim`, and bans sockets outside `adapters.hw` and `srs_hwsim`; a contract forbidding `srs_hwsim` from importing `srs` is added in P09, when the package gets code (ASSUMPTION).
- **Python 3.12** is fixed by `.python-version` and `requires-python`.
- **Dev tools** (ruff, mypy, pytest, hypothesis, import-linter, pre-commit, coverage) live in the root `dev` group. The runtime image installs only `--no-dev --no-editable --package srs`, so it carries no test or lint tool.
- **The image** is built in two stages from the same lockfile: the build stage runs `uv sync --frozen`, the runtime stage copies only the virtualenv (no compiler, no uv).

## Alternatives considered

1. **One package with sub-folders.** Rejected: the simulator would be able to import `srs.domain`, and the layer rule "hwsim shares only contracts" could not be checked by import-linter.
2. **Separate repositories or separate lockfiles.** Rejected: contract drift between API and console tests, and three dependency sets to keep in step.
3. **pip + requirements.txt or Poetry.** Rejected: uv is what Samay's gate and Dockerfile are built around, it resolves in seconds, and `--frozen` makes the install reproducible.

## Consequences

- Adding a dependency means editing one member's `pyproject.toml` and committing the new `uv.lock`; the reason goes into the handoff (RULES R3.11).
- A new package needs an entry in the workspace, in the mypy `files`, in the import-linter root packages and in the coverage `source_pkgs`.
- The Docker context must copy the lockfile and each member's `pyproject.toml` before its sources, so the dependency layer is cached until a dependency changes.
