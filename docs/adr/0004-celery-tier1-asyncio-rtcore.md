# ADR 0004: Celery runs Tier 1 and ingest; rtcore is a plain asyncio process, never a Celery task

| Field | Value |
|---|---|
| Status | **ACCEPTED** (follows ADR 0001, DEC-010) |
| Date | 2026-12-15 |
| Deciders | User (stack, ADR 0001); Developer (this record); Architect (P00 re-look: prefetch 1 and the lock-expiry rule ratified as loop DEC-013, `acks_late` marked ASSUMPTION) |

## Context

The user chose to keep Sutra's Celery and Redis deployment. Sutra's current scheduler dispatched each look as a Celery task with an ETA. That path cannot meet the real-time requirements:
- a frame lasts **100 ms**;
- an unacknowledged plan is resent after **30 ms**;
- plans leave at least **200 ms** before their frame.

Broker hops and ETA scheduling add tens of milliseconds of jitter that nothing can bound. Replacing that dispatch path is the core of the proposed architecture. The two tiers also have different time scales, so one runtime does not fit both.

## Decision

### Tier 1 and TLE ingest run on Celery

- **`planner-beat`** (Celery beat) schedules `tier1.plan_cycle` every `planner_period_s` (5 s, configuration). The beat schedule is in `srs.core.celery_app`, ported from Sutra `fast-scheduler-service/src/celery_app.py`.
- **`planner-worker`** (Celery worker) runs `tier1.plan_cycle` and the TLE ingest task. It logs in to MySQL as `srs_planner` (A7).
- The Celery app uses Redis as broker and result backend, the JSON serializer only (no pickle) and UTC (built in P00). P07 sets a worker prefetch of 1 together with the first task (DEC-013).
- ASSUMPTION (P07 decides, with a test): whether `tier1.plan_cycle` uses `acks_late`. With the Redis transport an unacknowledged task is redelivered only after the broker visibility timeout (one hour by default), so a late-acked cycle can replay long after beat has started newer ones. A periodic cycle is better acknowledged early, or given `expires` = `planner_period_s`, so a stale cycle is dropped rather than run; beat issues the next one within 5 s anyway.
- **One cycle at a time:** the task takes a Redis lock (`SET NX EX`) and skips the cycle if it is held. A cycle that runs long is not stacked behind the next one. If the lock expires while a cycle still runs, admission stays safe, because it is a conditional `UPDATE ... WHERE state='WAITING'` (ADR 0003).
- A task body is a thin shell: it builds a session and calls one use case in `srs.app`. The decision logic is in `srs.domain.tier1` and knows nothing about Celery (A1, A2).
- Tier 1 never talks to hardware (A4).

### rtcore is a plain asyncio process

- `rtcore` is its own service (`python -m srs.services.rtcore_main`) with one asyncio event loop. It owns the frame tick (`time.monotonic_ns()` anchored to UTC), Tier 2, the look compiler, the UDP gateway and the tracker.
- It is **never** a Celery task, and nothing in it is started from the broker. It is the only owner of the hardware socket (A4) and logs in as `srs_rtcore` (A7).
- It reads the plan from MySQL and is woken by Redis only as a hint. If Redis is down, rtcore keeps ticking and sending the frames already planned.
- The frame tick is paced by a monotonic clock, not by `sleep(0.1)`, so a late tick does not shift T0 (A9).

### Boundary

| | Celery tier | rtcore |
|---|---|---|
| Period | 5 s, minutes of slack | 100 ms, hard 30 ms resend |
| Runtime | Celery beat + worker (prefork) | one asyncio process |
| Writes | plan rows as `srs_planner` | execution rows as `srs_rtcore` |
| Talks to hardware | never | the only process that does |
| Redis down | Tier 1 pauses, data intact | keeps sending planned frames |

## Alternatives considered

1. **Tier 2 as Celery tasks with ETAs** (Sutra today). Rejected: unbounded latency and jitter against a 100 ms frame; RULES R1.5 lists it as deferred and needing a DEC entry.
2. **Tier 1 as an asyncio loop too.** Rejected for now: the user chose to keep Celery, and Celery beat plus a lock is enough at 5 s. Revisit with a new ADR if a cycle cannot finish in its period.
3. **A C++ or Rust real-time core.** Plan B only, after a failed soak (P09). The asyncio design keeps the compiler and gateway behind ports so the tick and send path could be replaced.

## Consequences

- P00 ships the Celery app skeleton (no tasks, empty beat schedule) and placeholder compose services for `planner-beat`, `planner-worker` and `rtcore`.
- P07 adds `tier1.plan_cycle`, the lock and the planner services; P08 adds rtcore; P09 adds the soak that tests the asyncio choice.
- Lint rules keep the boundary: the import-linter contract allows only `srs.services.rtcore_main` to reach `adapters.hw`, and no module under `srs.domain` or `srs.app` imports `celery`. P01 adds a contract that forbids `celery` and `srs.core.celery_app` in `srs.services.rtcore_main` and `srs.adapters.hw` (the domain is already covered by the A1 allow-list), so rtcore can never become a Celery task by an import.
