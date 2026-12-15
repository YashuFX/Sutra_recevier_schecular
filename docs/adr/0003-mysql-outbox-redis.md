# ADR 0003: MySQL is the source of truth, an outbox table carries events, Redis only wakes

| Field | Value |
|---|---|
| Status | **ACCEPTED** (follows ADR 0001, DEC-010) |
| Date | 2026-12-15 |
| Deciders | User (stack, ADR 0001); Developer (this record); Architect (P00 re-look: append-only `event` grants and the lock-expiry rule ratified as loop DEC-013, the rest of the P06 detail marked ASSUMPTION) |

## Context

ADR 0001 keeps Sutra's deployment stack: MySQL 8.4 and Redis 7. The architecture needs four things from the data layer:
1. one durable truth for plans, frames, looks, reports and tracks;
2. an ordered event stream the console can resume after a disconnect;
3. rules A7, A8 and A9 enforced by the database, not by discipline;
4. a cheap way to wake the API and the planner when something changed.

PostgreSQL would have given `LISTEN/NOTIFY` and `EXCLUDE` constraints. MySQL has neither, so the equivalents are chosen here.

## Decision

### MySQL 8.4 is the only source of truth

- InnoDB, `utf8mb4`, `READ COMMITTED`, time zone `+00:00`. Times are `BIGINT` `_us` columns (int64 µs UTC); audit rows add a `DATETIME(6)` column in UTC.
- Drivers: `asyncmy` for the API and rtcore, `PyMySQL` for Alembic and Celery workers. Schema changes run only in the one-shot `migrate` job (RULES R6.4), as the login `srs_migrate`.
- One use case is one transaction (A6): the state change and its `event` row commit together.
- Race-safe admission is a conditional update, `UPDATE task SET state='ADMITTED' WHERE id=? AND state='WAITING'`; the affected-row count decides the outcome. No `SELECT ... FOR UPDATE` across a cycle.

### An outbox: the `event` table

- Every state change that the console, the audit trail or another service must see inserts an `event` row **in the same transaction**. ASSUMPTION (the schema is P06's to confirm): the columns are `id BIGINT AUTO_INCREMENT` (the resume cursor), `type`, `aggregate`, `aggregate_id`, `payload JSON`, `created_us`.
- The `id` order is the event order. A consumer remembers the last `id` it handled and resumes with `WHERE id > ?`. ASSUMPTION (P06 / P11 must prove it against API-07 and API-08): with several concurrent writers an `AUTO_INCREMENT` id is allocated at insert but becomes visible at commit, so a reader can see id n+1 before id n commits and skip n. The relay must handle this gap (for example, hold the cursor at the first missing id until a short timeout, or serialise event inserts); loop finding FND-006.
- Rows are append-only (DEC-013): the application logins have `INSERT` and `SELECT` on `event`, never `UPDATE` or `DELETE`. ASSUMPTION (decided in P06 / P11, not bound here): retention runs as a separate job under a login that holds only `DELETE` on `event` (least privilege), not under the DDL-capable `srs_migrate`.

### Redis is a wake-up, never the truth

- After the transaction **commits**, the writer sends `PUBLISH events <event id>`. A lost wake-up costs latency only: every consumer also polls `event` on a timer, so nothing depends on pub/sub delivery.
- The same Redis is the Celery broker and result backend (ADR 0004) and holds the Tier 1 cycle lock (`SET key NX EX`). A lock that expires is safe because admission is a conditional update (DEC-013).
- Nothing is read from Redis to decide a plan, a frame or an admission. Losing Redis stops Tier 1 and the live console feed; it does not lose data, and rtcore keeps sending the frames already planned.
- Redis requires a password from a secret file; it publishes no port outside `127.0.0.1`.

### How A7, A8 and A9 are enforced (built in P06)

The mechanisms are those of ADR 0001. The column names below (`sent_us`, the status values) are ASSUMPTIONs that P06 confirms with DB-01 to DB-05.

| Rule | Mechanism |
|---|---|
| A7 write ownership | Four logins, `srs_api`, `srs_planner`, `srs_rtcore`, `srs_migrate`, with table- and column-level `GRANT`s. Plan rows (task, admission) are writable by `srs_planner` and `srs_api` only; execution rows (frame, look, report, track) by `srs_rtcore` only. Celery workers log in as `srs_planner`. A test connects as each login and asserts the other's tables refuse the write. |
| A8 a sent frame is never changed silently | `BEFORE UPDATE` and `BEFORE DELETE` triggers on `frame` and `look` that `SIGNAL SQLSTATE '45000'` once `sent_us` is set, except a status move to `CANCELLED` or `REPLACED`, which also inserts an `event` row. |
| A9 T0 is fixed at Start | A `BEFORE UPDATE` trigger on `experiment` that signals `45000` when `t0_us` changes while the state is `ARMED` or later. |

MySQL has no deferred constraints and no transactional DDL. Consequences: migrations are small and re-runnable, a failed multi-statement revision can leave a partial schema, and triggers are created by Alembic revisions through `op.execute`.

## Alternatives considered

1. **Redis streams as the event log.** Rejected: a second durable store with its own failure modes, and it breaks "one transaction commits the change and its event".
2. **Binlog or CDC (Debezium).** Rejected: a new service and a new operational skill for a single-host deployment.
3. **Publish before commit, or from the application only.** Rejected: a consumer could see an event whose transaction rolled back. The outbox plus a post-commit wake-up has no such window.

## Consequences

- P06 writes the schema, the four logins' grants, the triggers and their tests (DB-01 to DB-05, PLT-G15). P00 only creates the logins with schema-level privileges (`infra/mysql/init/01_users.sh`) and an empty baseline revision.
- P07 and P11 add the event relay: the API polls and subscribes, then serves the WebSocket and the resume endpoint from `event`.
- Anything that changes the stack or weakens A7 to A9 needs a new ADR and a DEC entry approved by the user.
