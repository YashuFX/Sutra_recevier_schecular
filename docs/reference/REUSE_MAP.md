# Reuse map: where to lift proven code from

Read-only reference. The goal is to build faster by porting code that already passed tests or gates. **Port, don't copy blindly.** Each port must fit this repo's layer rules and time rules (int64 µs UTC, pure domain), and it must arrive with its tests. Record each port in the phase handoff with the source path and commit.

**Never copy credentials.** Sutra has a Space-Track credential in its git history, and it must be rotated.

## Sources

| Short name | Path | Notes |
|---|---|---|
| SAMAY | `~/Desktop/DATS_Samay_Scheduler` | Gated through P15. Python 3.12, uv, FastAPI, PostgreSQL, Alembic, strict tooling, golden-test loop (tooling and domain are ported; its PostgreSQL layer is used only as a pattern) |
| SUTRA | `~/Desktop/Sutra_0925/suTra_simulation` | Current Sutra scheduler (FastAPI, MySQL, Redis, Celery, Next.js) and the simulators |
| SUTRA-OLD | `~/Desktop/SUTRA_OLD_FOLDER/SUTRA/suTra_Microservices` | Old system: C++ TurboDataLink UDP_Manager, Stone Soup tracking_service, RDP plots |
| DATS-MICRO | `~/Music/DATS_Micro` | Next.js micro-frontends, realtime client package |

## By phase

| Phase | Need | Port from | Notes |
|---|---|---|---|
| P00 | Tooling, Makefile gates, pre-commit, gitleaks, scripts `check_golden_index.py`, `check_code_rules.py`, `check_commit_msg.py`, `clean_clone_gate.sh`, `check_ports.sh`, Dockerfiles, compose, `/health` and `/metrics` | SAMAY `Makefile`, `pyproject.toml`, `.pre-commit-config.yaml`, `scripts/`, `infra/`, `docker-compose*.yml`, `backend/src/dats_samay/api/health.py`, `metrics.py`, `core/logging.py`, `core/settings.py` | Rename the package and ports; drop the PyQt console parts |
| P00 / P07 | Celery app, beat schedule, Redis broker config | SUTRA `backend/fast-scheduler-service/src/celery_app.py` | Tier 1 only; rtcore is never a Celery task |
| P01 | Clock port, µs time types, frozen-dataclass conventions, typed domain errors | SAMAY `core/clock.py`, `domain/types.py`, `domain/errors.py` | New here: frame grid, T0 rules, MET, experiment state machine |
| P02 | TLE parse/validate/Alpha-5, SGP4, TEME→ITRF→ENU, pass finder, visibility cone, pointing, range-rate | SAMAY `domain/ephemeris/*`, `adapters/orbit/*` (sgp4/skyfield, IERS data) | Radar Doppler is two-way: f_D = −2·f·ρ̇/c (SAMAY's is one-way) |
| P02 | TLE reconcile / dedupe | SUTRA `scheduling/task_reconciler.py`, `features/run_ingestion/` | Only the pure logic here; the Celery task wrapper comes in P07 |
| P02 | Cue box from TLE age | SUTRA `event_planner/cue.py` | Along-track stretch; age growth from Flohrer / Levit & Marshall |
| P03 | Scoring factors, mission importance, scheduler config | SUTRA `scheduling/scoring.py`, `mission.py`, `scheduler_config.py` | Make the factors pure functions of µs inputs |
| P03 | Capacity, admission | SUTRA `scheduling/scheduling_cycle.py` (candidate query, admission idea), `beam_allocator.py` (only the race lesson) | Beams are budgeted, not held per pass |
| P04 | EDF / dwell scheduler, utilisation | SUTRA `event_planner/dwell_scheduler.py` (µs EDF, EVT-04 result) | Add classes, search share, aging, frame spill |
| P05 | Header framing, CRC, codec cross-check pattern | SUTRA `sch_sim/sch_sim/hwsim/codec_v2.py`, `fast-scheduler-service/src/api/features/radar_config/load_parametrs/protocol/formats.py` | V3 = new body layouts plus a µs timestamp |
| P06 | Schema patterns, outbox/event table, Unit of Work, repositories, migrations, DB grants | SAMAY `adapters/db/*`, `backend/migrations/` (patterns only); SUTRA `fast-scheduler-service` MySQL models | MySQL 8.4 per ADR 0001: grants and triggers are rewritten in MySQL syntax |
| P07 | REST layout, problem+json errors, idempotency, auth, OpenAPI export | SAMAY `api/*`, `app/idempotency.py`, `app/auth.py`, `scripts/export_openapi.py` | |
| P08 | UDP socket ownership, RX/TX threads, ACK table ideas | SUTRA-OLD `TurboDataLink/UDP_Manager/src/udp_tx.cpp` (lessons only), SAMAY `adapters/hw/*` | Python asyncio first; C++ only if the soak fails (ADR) |
| P09 | Device simulator, fault injection, journal, debug port | SUTRA `sch_sim/sch_sim/hwsim/*` (`device.py`, `faults.py`, `journal.py`), SAMAY `hwsim/src/dats_hwsim/*` (`faults.py`, `debug.py`, `sky.py`) | Board stub at UDP level with a TLE truth sky |
| P10 | Track model, association, M-of-N | SUTRA `event_planner/track.py`, `detection.py`; SUTRA-OLD `tracking_service/.../tracking/*` (Stone Soup GNN / EKF) | Replace the Cartesian constant-velocity model with the SGP4-deviation state |
| P11 | WebSocket event stream, resume by cursor | SAMAY `api/ws.py`, `app/cursor.py` | |
| P12 | Console look and components, realtime client | SUTRA `frontend/src/services/Scheduler/*`, DATS-MICRO `packages/realtime`, `packages/tokens` | Next.js; console clock from `clock_sync` only |
