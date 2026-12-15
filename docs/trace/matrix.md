# Traceability matrix: architecture to phase to gate

Skeleton, created in P00 T11. It answers one question: for every part of the proposed architecture ([SUTRA_PROPOSED_ARCHITECTURE.md](../reference/SUTRA_PROPOSED_ARCHITECTURE.md)), which phase builds it and which gate IDs prove it. Each phase fills its own rows with the test files and the ADRs when it is gated.

How to read it:
- **Section** is a heading of the proposed architecture (or the ADR that refines it).
- **Phase** is the phase that builds it; gate IDs are the golden tests that prove it.
- A cell reading `to fill` is filled by the phase when it passes its gate. A phase never deletes a row.
- Platform and tooling gates (PLT-G01 to PLT-G14) belong to P00 and stay green in every later phase.

## Architecture sections

| Architecture section | Built in | Gate IDs | Test files | Decisions |
|---|---|---|---|---|
| §1 Layers and modules: layer rules A1 to A6, one package per layer | P00 | PLT-G12 | `tests/golden/test_PLT-G12_*` | ADR 0002 |
| §1 Control plane M1: ephemeris and TLE cue | P02 | PHY-01 to PHY-04, PHY-10 to PHY-12, PHY-20 to PHY-25 | to fill | to fill |
| §2 Tier 1 mission planner M2: score, horizon, admission, two capacity budgets | P03 | T1-01 to T1-06 | to fill | to fill |
| §2 Tier 1 on Celery beat and a worker, race-safe admission | P07 | API-01 to API-06 | to fill | ADR 0004 |
| §3 Tier 2 frame scheduler M3: class order, EDF, search share, guard, aging, spill-over | P04 | T2-01 to T2-07 | to fill | to fill |
| §3 Look compiler | P05 | CMP-01 to CMP-03 | to fill | to fill |
| §4 Time M4: global time, T0 on the 100 ms grid, MET, pause, resume, stop | P01 | C-01 to C-07 | to fill | to fill |
| §4 Clock quality and `clock_sync` every 1 s | P11 | API-07 to API-09 | to fill | to fill |
| §5 Experiment state machine | P01 | C-01 to C-07 | to fill | to fill |
| §5 Experiment control through the API | P07 | API-01 to API-06 | to fill | to fill |
| §6 ICD v3 M5: message bytes, CRC, fragmentation | P05 | ICD-01 to ICD-06 | to fill | ADR 0005 (P05) |
| §6 Gateway behaviour: send, ACK, resend, NOT_SENT, FAULTED | P08 | SYS-01 to SYS-04 | to fill | ADR 0004 |
| §6 Hardware simulator and the one-hour soak | P09 | SYS-05, SYS-07, PHY-30, PHY-31 | to fill | to fill |
| §7 Tracker and closed loop M9: GNN, EKF, 2-of-3, revisit, K+3 | P10 | TRK-01 to TRK-07, SYS-06 | to fill | to fill |
| §8 Fallback ladder: K+3 and K+4, preloaded look table | P13 | SYS-08 to SYS-11 | to fill | to fill |
| §9 Open hardware questions (B1, B2/B3, B10): configuration values, never constants | every phase | none (reviewed in each gate) | n/a | RULES R1.4 |
| M10 Operator console | P12 | GUI-01 to GUI-03 | to fill | to fill |

## Data and platform (rows that refine the architecture)

| Subject | Built in | Gate IDs | Test files | Decisions |
|---|---|---|---|---|
| MySQL as the source of truth; tables, grants (A7), immutable sent frames (A8), fixed T0 (A9), outbox | P06 | DB-01 to DB-05, PLT-G15 | to fill | ADR 0003 |
| Event stream: outbox relay, Redis wake-ups, resumable WebSocket | P11 | API-07 to API-09 | to fill | ADR 0003 |
| API schema stays equal to the exported OpenAPI | P07 | PLT-G16 | `tests/golden/test_PLT-G16_openapi_drift.py` | ADR 0001 |
| uv workspace and one lockfile | P00 | PLT-G02, PLT-G03 | `tests/golden/test_PLT-G02_lint.py`, `tests/golden/test_PLT-G03_types.py` | ADR 0002 |
| Cold build and image labels | P00 | PLT-G01 | `tests/golden/test_PLT-G01_cold_build.py` | ADR 0001 |
| Tests and coverage floors | P00 | PLT-G04 | `tests/golden/test_PLT-G04_coverage_floors.py` | DEC-011 |
| Healthy empty stack: db, redis, migrate, api | P00 | PLT-G05, PLT-G07 | `tests/golden/test_PLT-G05_*`, `tests/golden/test_PLT-G07_*` | ADR 0001 |
| No secrets in the tree or the history | P00 | PLT-G06 | `tests/golden/test_PLT-G06_*` | DEC-008 |
| Non-root images with a HEALTHCHECK | P00 | PLT-G08 | `tests/golden/test_PLT-G08_non_root_images.py` | DEC-012 |
| Ports bind 127.0.0.1 and follow RULES R6 | P00 | PLT-G09 | `tests/golden/test_PLT-G09_ports.py` | ADR 0001 |
| Commit messages: Conventional, `Phase:` footer, no AI attribution | P00 | PLT-G10 | `tests/golden/test_PLT-G10_commit_messages.py` | RULES R7 |
| Time rules: UTC only, no `datetime.now()` outside the clock | P00 | PLT-G11 | `tests/golden/test_PLT-G11_time_rules.py` | RULES R4 |
| Loop checks: golden index and state file | P00 | PLT-G13 | `tests/golden/test_PLT-G13_*` | RULES R9 |
| Clean-clone gate in a private compose project | P00 | PLT-G14 | `tests/golden/test_PLT-G14_clean_clone_gate.py` | RULES R6 |
| Tier 1 on Celery, rtcore on asyncio | P00 skeleton, P07 and P08 build | none in P00 | `tests/unit/test_celery_app.py` | ADR 0004 |
| End-to-end run, release | P13 | SYS-08 to SYS-11 | to fill | to fill |

## Maintenance

- A phase fills the `Test files` and `Decisions` cells of its rows when it passes its gate.
- A gate ID that appears in no row is a gap: `scripts/check_golden_index.py` already refuses an ID without a phase, and the architecture review after each phase checks this matrix.
- A requirement that has no gate ID is written here as `none`, with the reason, so the gap is visible.
