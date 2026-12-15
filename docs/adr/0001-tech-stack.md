# ADR 0001: Tech stack and runtime layout

| Field | Value |
|---|---|
| Status | **ACCEPTED** by the user on 2026-12-15 (loop DEC-010: MySQL + Redis + Celery; supersedes the PostgreSQL proposal DEC-001) |
| Date | 2026-12-15 (first proposed 2026-12-14 with PostgreSQL; the user chose MySQL + Redis + Celery) |
| Deciders | User |

## Context

The proposed Sutra architecture ([reference](../reference/SUTRA_PROPOSED_ARCHITECTURE.md)) needs four things:
- a seconds-scale control plane (Tier 1, API, persistence);
- a 100 ms real-time core (Tier 2, frame clock, gateway, tracker) on GPS time;
- a hardware simulator at the UDP boundary;
- an operator console.

The user chose to keep the current Sutra deployment stack: **MySQL + Redis + Celery**. The toolchain, loop method and domain code (SGP4, passes, golden tests) are still ported from the DATS Samay Scheduler. The Celery and MySQL patterns are ported from the current Sutra code (see [REUSE_MAP.md](../reference/REUSE_MAP.md)).

## Decision

### Language and tooling

| Area | Choice | Why |
|---|---|---|
| Backend language | Python 3.12 | Same as Sutra and Samay; sgp4 / Skyfield / numpy |
| Packaging | uv workspace, `uv.lock` pinned | Proven in Samay |
| API | FastAPI + Pydantic v2, problem+json errors, OpenAPI exported | Ported from Samay |
| Database | **MySQL 8.4 LTS** (InnoDB, `utf8mb4`, `READ COMMITTED`), SQLAlchemy 2 + Alembic. Drivers: `asyncmy` (async, API / rtcore) and `PyMySQL` (sync, Alembic / Celery). An `event` outbox table is the durable, ordered record of every change | The user's choice; it matches the current Sutra deployment |
| Cache / messaging | **Redis 7**. Uses: the Celery broker and result backend; a pub/sub wake-up for the event stream and `clock_sync`; the Tier 1 cycle lock | The user's choice. Redis is never the source of truth: the WebSocket resume cursor reads the MySQL `event` table |
| Tier 1 runner | **Celery beat** (every `planner_period_s` = 5 s) → **Celery worker** task `tier1.plan_cycle` (a Redis lock means one cycle at a time; admission is still a conditional `UPDATE … WHERE state='WAITING'`). TLE ingest and housekeeping jobs are Celery tasks too | The user's choice; ported from Sutra `fast-scheduler-service/src/celery_app.py` |
| Real-time core | Python 3.12 asyncio service `rtcore`: a frame tick on `time.monotonic_ns()` anchored to UTC, Tier 2, compiler, UDP gateway and tracker. **Not a Celery task** | A 100 ms frame with a 30 ms ACK resend cannot run on broker latency and Celery ETA. Replacing the Celery ETA + Redis LPUSH dispatch path is the point of the proposed architecture. The 1 h soak proves it. Fallback: a C++ gateway only if the soak fails |
| Orbit | python-sgp4 (Vallado) + Skyfield for frames, pinned IERS / leap-second data | Ported from Samay `adapters/orbit` |
| Tracker | numpy EKF (SGP4-deviation state), GNN association | Small and testable |
| Hardware simulator | Python asyncio UDP board stub (`hwsim`) with a TLE truth sky, a timed look queue and fault injection | Ported from Sutra `sch_sim/hwsim` and Samay `dats_hwsim` |
| Console | Next.js 15 + React + TypeScript, WebSocket client | Same stack as the current Sutra console and DATS_Micro |
| Quality gate | ruff, ruff format, mypy --strict, pytest + hypothesis + pytest-timeout, import-linter, coverage floors, gitleaks, pre-commit; ESLint + tsc + vitest for the console | Ported from Samay |
| Containers | Docker Compose: one base file plus `dev` / `prod` overrides; multi-stage slim images, non-root uid 10001, healthchecks, migrations in a one-shot `migrate` job | Samay rules |

### How the architecture rules map onto MySQL

| Rule | Mechanism |
|---|---|
| A7 write ownership | MySQL users `srs_planner`, `srs_rtcore`, `srs_api`, with table- and column-level `GRANT`s |
| A8 a sent frame is immutable | `BEFORE UPDATE` / `BEFORE DELETE` triggers with `SIGNAL SQLSTATE '45000'`, except `status` → CANCELLED / REPLACED |
| A9 T0 never moves | a `BEFORE UPDATE` trigger on `experiment.t0_us` once the state ≥ ARMED |
| Race-safe admission | `UPDATE task SET state='ADMITTED' WHERE id=? AND state='WAITING'`; the rowcount decides the outcome |
| Event stream | an `event` row in the same transaction as the change (outbox), then a Redis `PUBLISH` wake-up after commit. The API relays to the WebSocket; resume reads `event` by id |

### Compose services

| Service | Role |
|---|---|
| `db` | MySQL 8.4 |
| `db-test` | MySQL, profile `test`, tmpfs |
| `redis` | Redis 7 (broker, pub/sub, locks) |
| `migrate` | One-shot Alembic job |
| `api` | REST + WebSocket |
| `planner-beat` | Celery beat (the Tier 1 schedule) |
| `planner-worker` | Celery worker (Tier 1 cycle, TLE ingest) |
| `rtcore` | Tier 2, gateway, tracker (asyncio) |
| `hwsim` | Hardware simulator (profile `sim`) |
| `console` | Operator console |

### Ports (host, bound to 127.0.0.1, from `.env`)

These ports are checked free on this machine. 3306, 6379, 5432, 8000–8004, 3000 and Samay's 55432 / 18080 / 18090 / 18091 are in use, so the default MySQL and Redis ports cannot be used on the host. Inside the compose network the services keep their normal ports (3306 / 6379).

| Port | Use |
|---|---|
| 57306 | db (MySQL) |
| 57307 | db-test |
| 57379 | redis |
| 28080 | api |
| 28081 | rtcore metrics |
| 28090 / udp | hwsim board port |
| 28091 | hwsim debug port |
| 23100 | console |
| 58306 / 58307 / 58379 / 29080 | System-test (gate) stack |

## Alternatives considered

1. **PostgreSQL 16 with an outbox and no broker** (the first proposal). It would allow more direct reuse of Samay's database layer (LISTEN/NOTIFY, EXCLUDE). The user rejected it on 2026-12-15 to stay on Sutra's MySQL + Redis + Celery.
2. **Run Tier 2 as Celery tasks.** Rejected: this is the old ETA dispatch path that the architecture replaces, and broker latency does not fit a 100 ms frame.
3. **A C++ or Rust real-time core from day one.** Measure first; move only the tick and send path if the soak fails.

## Consequences

- P00 ports Samay's tooling and Sutra's Celery app skeleton. The stack is db (MySQL) + redis + migrate + api, all healthy.
- P06 writes MySQL migrations (grants, triggers) instead of porting Samay's PostgreSQL ones. That takes more work than a straight port.
- P07 runs Tier 1 on Celery beat + a worker; P11 relays the outbox through Redis pub/sub.
- Changing any row of the stack later needs a new ADR and a DEC entry approved by the user.
