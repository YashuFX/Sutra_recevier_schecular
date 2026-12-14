# ADR 0001: Tech stack and runtime layout

| Field | Value |
|---|---|
| Status | **PROPOSED**: waiting for the user's approval (loop DEC-001). P00 builds this stack once it is approved. |
| Date | 2026-12-14 |
| Deciders | User (approves) · setup session (proposes) |

## Context

The proposed Sutra architecture ([reference](../reference/SUTRA_PROPOSED_ARCHITECTURE.md)) needs:
- a seconds-scale control plane (Tier 1, API, persistence);
- a 100 ms real-time core (Tier 2, frame clock, gateway, tracker) on GPS time;
- a hardware simulator at the UDP boundary;
- an operator console.

The fastest safe path is to reuse the toolchain and code of the DATS Samay Scheduler. It passed gates P00 to P15 with the same loop method and the same kind of domain (SGP4, passes, versioned planning, an executor against a simulator). See [REUSE_MAP.md](../reference/REUSE_MAP.md).

## Decision (proposed)

### Language and tooling

| Area | Choice | Why |
|---|---|---|
| Backend language | Python 3.12 | Same as Sutra and Samay; sgp4 / Skyfield / numpy |
| Packaging | uv workspace, `uv.lock` pinned | Proven in Samay |
| API | FastAPI + Pydantic v2, problem+json errors, OpenAPI exported | Ported from Samay |
| Persistence | **PostgreSQL 16** + SQLAlchemy 2 + Alembic, outbox `event` table | Samay's schema, Unit of Work and event stream are gated. **Deviation:** the approval deck named MySQL + Redis Streams + Celery. See "Alternatives". |
| Tier 1 runner | asyncio periodic task in the `planner` service (5 s), conditional-update admission | No Celery beat needed for one periodic job |
| Real-time core | Python 3.12 asyncio service `rtcore`: frame tick on `time.monotonic_ns()` anchored to UTC, Tier 2, compiler, UDP gateway, tracker | One language; measured by the 1 h soak (SYS gate). **Fallback:** move the tick and send into a small C++ gateway only if the soak fails (risk-review Plan B) |
| Orbit | python-sgp4 (Vallado) + Skyfield for frames, pinned IERS / leap-second data | Ported from Samay `adapters/orbit` |
| Tracker | numpy EKF (SGP4-deviation state), GNN association | Small and testable. Stone Soup only as a reference |
| Hardware simulator | Python asyncio UDP board stub (`hwsim`) with a TLE truth sky, a timed look queue and fault injection | Ported from Sutra `sch_sim/hwsim` and Samay `dats_hwsim` |
| Console | Next.js 15 + React + TypeScript, WebSocket client | Same stack as the current Sutra console and DATS_Micro |
| Quality gate | ruff, ruff format, mypy --strict, pytest + hypothesis + pytest-timeout, import-linter, coverage floors, gitleaks, pre-commit; ESLint + tsc + vitest for the console | Ported from Samay |
| Containers | Docker Compose: one base file plus `dev` / `prod` overrides; multi-stage slim images, non-root uid 10001, healthchecks, migrations in a one-shot `migrate` job | Samay rules R6 |

### Compose services

| Service | Role |
|---|---|
| `db` | PostgreSQL |
| `db-test` | Profile `test`, tmpfs |
| `migrate` | One-shot migration job |
| `api` | REST + WebSocket |
| `planner` | Tier 1 |
| `rtcore` | Tier 2, gateway, tracker |
| `hwsim` | Hardware simulator (profile `sim`) |
| `console` | Operator console |

### Ports (host, bound to 127.0.0.1, from `.env`)

These ports are checked free on this machine. 5432, 6379, 8000–8004, 3000, 3306 and Samay's 55432 / 18080 / 18090 / 18091 are in use.

| Port | Use |
|---|---|
| 57432 | db |
| 57433 | db-test |
| 28080 | api |
| 28081 | rtcore metrics |
| 28090 / udp | hwsim board port |
| 28091 | hwsim debug port |
| 23100 | console |
| 58432 / 58433 / 29080 | System-test (gate) stack |

## Alternatives considered

1. **The approval deck's stack: MySQL + Redis Streams + Celery beat.**
   - It is closer to today's Sutra code.
   - But today's dispatch path (Celery ETA, Redis LPUSH, 50 ms ACK poll) is exactly what this architecture replaces.
   - Samay's PostgreSQL outbox already gives ordered, durable events without Redis.
   - Choose this only if Sutra deployment must stay on MySQL.
2. **C++ or Rust real-time core from day one.**
   - It has tighter jitter.
   - But it is slower to build, and the 200 ms lead is about 3,300× the LAN round trip.
   - Measure first; move only the tick and send path if the soak fails.
3. **No console in this repository** (reuse the existing Sutra console).
   - It is faster to start.
   - But the existing console keeps its own clock and talks to the old API.
   - It is kept as P12 so it can be dropped if the user prefers.

## Consequences

- P00 ports Samay's tooling. Its gates (`make gate-quick`, `make gate`, clean-clone gate) exist from the first phase.
- The real-time numbers (send jitter, ACK latency, NOT_SENT) are proven by the system soak, not assumed.
- Changing any row of the stack later needs a new ADR and a DEC entry approved by the user.
