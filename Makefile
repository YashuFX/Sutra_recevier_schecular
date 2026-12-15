# Sutra receiver scheduler: developer and gate entry points (P00 T9). Run `make help`.
# Ported from DATS_Samay_Scheduler/Makefile (RULES R1.6), renamed for srs and moved to MySQL.
#
#   gate-quick   static checks + unit and golden tests (< 2 min): run before each commit
#   gate         gate-quick + every test except `system` (the db-test and running-stack integration
#                tests) with coverage floors (DEC-011) + hadolint + the stack's health (needs Docker)
#   gate-system  the `system` tests: PLT-G01 cold build and PLT-G14 clean-clone gate (minutes)
#   gate-all     gate + gate-system: what the Reviewer runs
#
# Test split (pyproject markers): `integration` tests need the real MySQL `db-test` (make
# test-up) or the running srs stack; `system` tests build images or start a whole private
# stack. gate-quick runs neither. The clean-clone gate runs `make gate`, never gate-system.
# Every target runs from the repository root: lint-imports needs it (FND-013).

SHELL := /bin/bash
.SHELLFLAGS := -euo pipefail -c
.DEFAULT_GOAL := help
THIS_MAKEFILE := $(lastword $(MAKEFILE_LIST))

# Ports and secret paths of the developer's stack, read from .env (Make syntax is enough: it is
# plain KEY=VALUE). Exported so pytest and scripts/check_stack_health.py see the same ports as
# compose (an unset one is exported empty: readers treat empty as unset). The system-test stack
# (sys-up) overrides them per command.
-include .env
export DB_TEST_HOST_PORT API_HOST_PORT DB_MIGRATE_PASSWORD_FILE

# Passed to docker compose (the build args, the image tag and the /health/live version). A value
# already set in the environment wins.
GIT_SHA := $(or $(GIT_SHA),$(shell git rev-parse --short HEAD 2>/dev/null),unknown)
BUILD_TIME_UTC := $(or $(BUILD_TIME_UTC),$(shell date -u +%Y-%m-%dT%H:%M:%SZ))
export GIT_SHA BUILD_TIME_UTC

UV_RUN := uv run --frozen
COMPOSE := docker compose
SERVICE ?=
UP_TIMEOUT_S ?= 120

# The system-test stack: its own compose project and ports (RULES R6, DEC-010), never `srs`.
SYS_PROJECT := srs_sys
SYS_ENV := COMPOSE_PROJECT_NAME=$(SYS_PROJECT) DB_HOST_PORT=58306 DB_TEST_HOST_PORT=58307 \
           REDIS_HOST_PORT=58379 API_HOST_PORT=29080

# hadolint runs from a digest-pinned container image, so the gate needs only Docker.
HADOLINT_IMAGE := hadolint/hadolint:v2.12.0@sha256:30a8fd2e785ab6176eed53f74769e04f125afb2f74a6c52aef7d463583b6d45e

.PHONY: help bootstrap up down logs test-up test openapi openapi-check lint \
        gate-quick gate gate-static gate-coverage gate-hadolint gate-stack gate-system gate-all \
        clean-clone-gate \
        sys-up sys-down clean print-build-args

help: ## list the targets
	@grep -E '^[a-z-]+:.*## ' $(THIS_MAKEFILE) | sed -E 's/:.*## /\t/' | column -t -s $$'\t'

bootstrap: ## install the locked environment and git hooks, create .env and dev secrets if missing
	uv sync --frozen
	@if [ -d .git ]; then $(UV_RUN) pre-commit install --install-hooks --hook-type pre-commit --hook-type commit-msg; fi
	@if [ ! -f .env ]; then cp .env.example .env && echo "created .env from .env.example"; fi
	scripts/gen_dev_secrets.sh

up: ## build and start db, redis, migrate (alembic to head) and api; wait until healthy
	$(COMPOSE) up --detach --wait --wait-timeout $(UP_TIMEOUT_S) --build

down: ## stop the stack and the test database (volumes are kept: never -v)
	$(COMPOSE) --profile test down

logs: ## follow logs; SERVICE=api for one service
	$(COMPOSE) logs --follow --tail=100 $(SERVICE)

test-up: ## start the throwaway test database (profile test, tmpfs, port DB_TEST_HOST_PORT)
	$(COMPOSE) --profile test up --detach --wait --wait-timeout $(UP_TIMEOUT_S) db-test

test: test-up ## all tests (unit, golden, integration on db-test) with coverage (PLT-G04)
	$(UV_RUN) pytest --cov

openapi: ## regenerate contracts/openapi.json from create_app()
	$(UV_RUN) python -I scripts/export_openapi.py

openapi-check: ## fail when contracts/openapi.json is stale (PLT-G16)
	$(UV_RUN) python -I scripts/export_openapi.py --check

lint: ## ruff, format check, mypy, import-linter
	$(UV_RUN) ruff check .
	$(UV_RUN) ruff format --check .
	$(UV_RUN) mypy
	$(UV_RUN) lint-imports

gate-static: lint openapi-check ## everything that needs no tests
	$(UV_RUN) python -I scripts/check_code_rules.py
	$(UV_RUN) python -I scripts/check_golden_index.py
	$(UV_RUN) python -I scripts/check_state.py
	scripts/check_ports.sh
	uv lock --check

gate-quick: gate-static ## static checks + unit and golden tests, no database (< 2 min)
	$(UV_RUN) pytest -m "not integration and not system" --no-cov -q

gate-coverage: test-up ## every test except `system`, incl. integration; floors of DEC-011 (PLT-G04)
	$(UV_RUN) pytest -m "not system" --cov -q --cov-report=term --cov-report=json:coverage.json
	$(UV_RUN) python -I scripts/check_coverage_floors.py coverage.json

gate-hadolint: ## PLT-G01 / PLT-G08: the service Dockerfile has no hadolint finding
	docker run --rm -i -v "$(CURDIR)/.hadolint.yaml:/.config/hadolint.yaml:ro" $(HADOLINT_IMAGE) hadolint - < infra/docker/service.Dockerfile

gate-stack: up ## PLT-G05 / PLT-G07: the stack is healthy, /health/live version == GIT_SHA, db at head
	$(UV_RUN) python -I scripts/check_stack_health.py

gate: gate-quick gate-coverage gate-hadolint gate-stack ## the full local gate (needs Docker)
	@echo "gate: all steps passed for $(GIT_SHA)"

gate-system: ## the `system` tests: PLT-G01 cold build (<= 6 min) and PLT-G14 clean-clone gate
	$(UV_RUN) pytest -m system --no-cov -s -q

gate-all: gate gate-system ## gate + gate-system (the Reviewer's command)
	@echo "gate-all: all steps passed for $(GIT_SHA)"

clean-clone-gate: ## fresh clone of HEAD -> bootstrap -> make gate in project srs_gate_<sha> (PLT-G14)
	scripts/clean_clone_gate.sh

sys-up: ## start the system-test stack: project srs_sys, ports 58306 / 58307 / 58379 / 29080
	$(SYS_ENV) $(COMPOSE) --project-name $(SYS_PROJECT) --profile test up --detach --wait --wait-timeout $(UP_TIMEOUT_S) --build

# Only the throwaway srs_sys project is removed with its volumes; `down` of the dev stack never is.
sys-down: ## remove the system-test stack and its volumes (project srs_sys only)
	$(SYS_ENV) $(COMPOSE) --project-name $(SYS_PROJECT) --profile test down --volumes

print-build-args: ## show the build arguments passed to docker compose
	@env | grep -E '^(GIT_SHA|BUILD_TIME_UTC)=' | sort

clean: ## remove caches and coverage data (never Docker volumes)
	rm -rf .mypy_cache .ruff_cache .pytest_cache .import_linter_cache .coverage coverage.json htmlcov
	find . -name __pycache__ -type d -not -path './.venv/*' -prune -exec rm -rf {} +
