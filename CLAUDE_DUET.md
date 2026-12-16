# Claude Duet: finish phase P06

This file tells a Claude Duet session exactly how to pick up the Sutra scheduler receiver (`schedular_receiver`) build and finish **phase P06 (Persistence)** without losing any earlier context. Read all of it before you do anything.

## 1. Where things stand (2026-12-16)

| Item | Value |
|---|---|
| Repo | `/home/admin-yash/Desktop/schedular_receiver` |
| Branch | `main` |
| Last merge | `10a8b7b` merge: P05 look compiler and ICD v3 codec |
| Tags | `gate-P03`, `gate-P04` (a38b8bd), `gate-P05` (10a8b7b) |
| Tests on main | `make gate-quick` 2230 passed; full gate 2236 passed, coverage 99.57 % |
| Import contracts | 13 kept, 0 broken |
| Golden index | 97 ids, 0 problems |
| Loop STATE | `phase: P05`, `step: PHASE-CHECK`, `next_role: Reviewer` (both P05 phase checks are already written; see §3) |

**Finished phases:**
- **P04 (Tier 2 frame scheduler):** took 3 review rounds. DEC-026, DEC-027, DEC-027a (no-starvation guard) and DEC-027b (T2-03 is a burst bound; the user approved this as E-003).
- **P05 (look compiler + ICD v3 codec):** passed in 1 round. DEC-028 to DEC-032; ADR 0005 and `contracts/icd_v3.md` written.

**The user's instruction for this session:** finish **P06**, merge it into `main`, and stop there so the user can review it.

## 2. The context lives in the local loop files: read them, never delete them

These paths are **gitignored on purpose** (user rule: loop and agent files stay local and are never committed or force-added):

- `loop_dev_plan/`: the whole loop: state, phases, reviews, decisions, golden tests
- `.claude/agents/`: the role definitions `srs-developer`, `srs-reviewer`, `srs-physics-reviewer`, `srs-architect` and `srs-designer`
- `CLAUDE.md`, `AGENTS.md`

They exist only on this machine. If you are working in a fresh clone and `loop_dev_plan/` is missing, **stop and tell the user**. Do not rebuild it from memory.

Read in this order:
1. `loop_dev_plan/START_HERE.md`, then `loop_dev_plan/CURRENT_STATE.md`
2. `loop_dev_plan/state/STATE.md`, `state/HANDOFF.md`
3. `loop_dev_plan/PROTOCOL.md` (steps, roles, review rounds, gate, escalation), `RULES.md`
4. `loop_dev_plan/state/DECISIONS.md`, `state/FINDINGS.md`, `state/ESCALATION.md`
5. `loop_dev_plan/phases/P06_persistence.md`, the phase you build
6. `loop_dev_plan/reviews/P05/PHASE_CHECK.md` and `PHASE_CHECK_physics.md`, which hold the notes P06 must absorb
7. `loop_dev_plan/ARCHITECTURE.md` §4 (tables), `golden_tests/GT_API.md` (DB-01 to DB-05), `GT_PLATFORM.md` (PLT-G15)
8. `loop_dev_plan/LOOP_PROMPT.md`, which explains how to run the loop

## 3. What to do: P06 step by step

Each step is one role with fresh context. If you can launch subagents, use the matching `srs-*` agent from `.claude/agents/`. If you can't, play the roles one after another, re-read the role file before each role, and keep the roles separate: a reviewer never reviews its own code.

**Step 0: Architect folds in the P05 phase-check notes, then opens P06.**
Copy these into `phases/P06_persistence.md`, rule on each, and record any new DEC as ACCEPTED with its reasons:
- **Reviewer notes (`reviews/P05/PHASE_CHECK.md` §6):**
  - **N1:** annotate the GT_API DB-01 row to match DEC-030. The key is `(experiment_id, frame_id, look_id)`, and `look_id` is not unique on its own. Also decide `frame_id` vs `frame_k`. This is an annotation only; no golden value changes.
  - **N2:** before T1, define the frame status machine and where ack, resend, outcome and DEGRADED data live. DB-03 must protect **both frame and look rows** against UPDATE and DELETE, tested column by column, with only the allowed status moves. Widen T1's look columns.
  - **N3:** T2 starts with a **MySQL privilege spike**. `srs_migrate` has no GRANT OPTION, SUPER or SET_USER_ID, and `log_bin=1` with `log_bin_trust_function_creators=0`, so GRANT/REVOKE and CREATE TRIGGER will probably fail. Test on a fresh volume and on an existing one. `downgrade` must remove triggers and grants (PLT-G15).
  - **N4:** shape `event` for FND-006 (the outbox id gap) and confirm the DEC-013 ASSUMPTIONs. Add a test that the experiment `state` CHECK equals the domain enum, and allow exactly one NULL-to-value write of `t0_us` at ARM.
  - **N5:** the P06 demo uses `pytest -m db`, but that marker is not registered (`--strict-markers`). Use `-m integration`, or register `db` on purpose.
  - **N6:** FX1 to FX6 are separate small commits. A bundled commit in P06 is a **MAJOR** finding.
- **Physics notes (`reviews/P05/PHASE_CHECK_physics.md`):**
  - **PC5-P1 (column types):**
    - every time column is BIGINT µs; never DATETIME, TIMESTAMP, FLOAT or DOUBLE for time;
    - angles are INT millidegrees with CHECKs, rx offsets SMALLINT, ranges INT UNSIGNED metres;
    - ids are unsigned or BIGINT, never signed INT (a signed `look_id` breaks at 9.7 days);
    - `doppler_hz` keeps its wire sign;
    - a search look stores NULL `task_id`;
    - the class is stored by its domain name;
    - include a round-trip equality test.
  - **PC5-P2 (enough to re-verify a sent plan):**
    - keep the rx offsets in order, or the encoded plan bytes, so a test can recompute the stored sha256 (A8 / DB-03);
    - store the DEGRADED reasons, `age_us`, and `sigma_m` and `half_angle_deg` as DOUBLE;
    - recommended: predicted mid-dwell range and range rate per look;
    - keep a per-experiment record of the settings the stored numbers depend on.
  - **PC5-P3:** a stored site is DOUBLE, never DECIMAL, or the P07 exact-match site guard will refuse every look.
  - **PC5-P4:** the same DB-01 item as N1.
  - **PC5-P5 and PC5-P6** are information for P08 and the negative-frame rule.

Then set STATE to `phase: P06`, `step: PLAN`, `round: 1`, `next_role: Developer`.

**Step 1: Developer, slice S1** on branch `phase/P06-persistence`, created from `main` at 10a8b7b:
- **FX1 to FX6 first**, each as its own commit with its tests. They are listed in the phase file:
  - FX1: DEC-031, the 255-look bound;
  - FX2: doc wording;
  - FX3: three fragmenter boundary tests;
  - FX4: a `type: ignore` reason;
  - FX5: **split `core/settings.py` before adding any key**, because it is at the 400-line limit;
  - FX6: the process rule.
- **Then T1 and T2:** migrations 0002 (tables) and 0003 (users, grants, triggers), starting with the privilege spike.
- Run `make gate-quick` and keep it green.

**Step 2: Developer, slice S2:** T3 (async SQLAlchemy and `asyncmy` engines per MySQL login, Unit of Work, repositories, outbox writer) and T4 (`admit_task` as a conditional update, plus a race test with 2 sessions giving exactly one admit). Run the full `make gate` (docker), then set STATE `step: REVIEW`.

**Step 3: Review.** The phase file says `Physics: no`, so `srs-reviewer` reviews alone:
- clean-clone gate (`scripts/clean_clone_gate.sh`);
- DB-01 to DB-05 and PLT-G15;
- findings with severities.

It is a good idea to also ask `srs-physics-reviewer` to check PC5-P1 to PC5-P3 (units and precision).

At most **3 review rounds**. Any BLOCKER or MAJOR goes to FIX (Developer), then the next round.

**Step 4: Gate, then Architect (ARCH):**
- write `reviews/P06/GATE.md`, then `reviews/P06/ARCH.md`;
- merge `phase/P06-persistence` into `main` with `--no-ff`, following the gate-P05 pattern: subject `merge: P06 ...`, footers `Phase: P06` and `Refs: reviews/P06/GATE.md, reviews/P06/ARCH.md`;
- create an annotated tag `gate-P06`.

**Step 5: Phase check** (a fresh Reviewer, PROTOCOL §6a) writes `reviews/P06/PHASE_CHECK.md`. Then **STOP**. Do not start P07. The user reviews P06 first.

## 4. Hard rules (breaking one is a BLOCKER)

- **Never add an AI co-author or `Co-Authored-By` line** to any commit or merge message.
- **Never push**, and never force anything. Merge locally into `main` only. Never rewrite history.
- **Never commit or force-add** `loop_dev_plan/`, `.claude/`, `CLAUDE.md` or `AGENTS.md`.
- **Never change a golden value or re-record a hash.** If one looks wrong, write `state/ESCALATION.md`, set STATE to `BLOCKED` and stop for the user. CMP-02 sha256 `c4c57ef6…722de2` and T2-07 `b020c3e0…cf4c5` must stay unchanged.
- **Escalate to the user, don't decide:**
  - a stack, RULES or DEC change that needs the user;
  - a change to `docker-compose*.yml` or the MySQL init script (the privilege spike may need one);
  - secrets;
  - anything destructive;
  - a hardware question (Q-board, B2/B3, B10 and so on).
- Port before you write (RULES R1.6, `docs/reference/REUSE_MAP.md`). Passwords come from `*_FILE` secrets, never from a migration.
- Do not touch any client document (PDR, ATP, PPT) outside this repo.
- End every step by updating `state/STATE.md` and `state/HANDOFF.md` and appending a line to `state/HISTORY.md` (PROTOCOL §8). Run `scripts/check_state.py` and `scripts/check_golden_index.py`.

## 5. When P06 is done, report to the user

- the merge commit hash and the `gate-P06` tag;
- gate numbers: tests, coverage, contracts;
- DB-01 to DB-05 and PLT-G15 results;
- new DECs, any escalation, and how the privilege spike came out;
- the phase-check verdict and notes for P07.

Then wait. The user reviews P06 before P07 starts.
