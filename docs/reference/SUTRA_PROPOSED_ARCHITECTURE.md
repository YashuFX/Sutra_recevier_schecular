# Sutra scheduler: proposed architecture (design input)

Read-only reference. This file records the architecture approved for planning in October 2026 (approval deck `Sutra_Scheduler_Architecture_Approval.pptx`), plus the corrections from the review of 29 Oct to 5 Nov 2026. The diagram is in [`sutra_scheduler_architecture.eraser`](sutra_scheduler_architecture.eraser). Where this file and the code disagree, open a finding: the code wins once it has passed a gate.

Mode under design: **CUED_SEARCH_AND_TRACK** of LEO satellites from TLE cues.

## 1. Layers and modules

| Layer | Modules | Rate |
|---|---|---|
| Operator | **M10** operator console | human |
| Control plane | **M1** ephemeris + TLE cue · **M2** task manager + Tier 1 mission planner | seconds |
| Real-time core (GPS clocked) | **M4** frame clock + K+2 lead + global time · **M3** Tier 2 frame scheduler · **M9** tracker + adaptive revisit · look compiler | 100 ms |
| Hardware gateway + board | **M5** hardware gateway + ICD v3 · **M6** beam steering (phases, master card, PA) · **M7** digital beamforming (VCK190) · **M8** detection (CFAR) + reports | µs to ms |

M6, M7 and M8 run on the radar hardware. This repository builds M1 to M5, M9 and M10, plus a **hardware simulator** that stands in for M6 to M8 at the UDP boundary.

## 2. Tier 1: mission planner (M2)

**Cycle**
- Runs every 5 s.
- Ranks candidates over a 600 s horizon.
- Admits a task 60 s before it is needed (`admit_lead_s`).

**Score**
- `S = w_p·priority + w_t·deadline_urgency + w_m·mission_importance + w_r·revisit_urgency`.
- Weights default to 0.40 / 0.35 / 0.15 / 0.10 and are configuration.
- Factor definitions come from `suTra_simulation/.../scheduling/scoring.py`.

**Admission**
- A task moves to `ADMITTED` only through a conditional update, so two cycles can never admit it twice.
- Otherwise it stays `WAITING` with a reason.

**Capacity has two budgets, both configuration** (correction of 5 Nov 2026):
- **Receive beams:** `rx_beams_total` and `rx_beams_per_object` (example 140 and 7).
- **Transmit time:** Σ (dwell ÷ revisit) over admitted tasks ≤ `tx_occupancy_cap` (for example 0.70). The rest is kept for search.
- Receive beams only see where a transmit beam points. A 10-pulse look at 2,000 km takes about 133 ms, so a beam count alone over-admits.

**Hardware:** Tier 1 never sends anything to hardware.

## 3. Tier 2: frame scheduler (M3)

**Frame grid**
- Frame k starts at `T0 + k × 100 ms`.
- At tick k (time `T0 + k × 100 ms`) Tier 2 plans frame **k + lead_frames**; the default lead is 2.
- Plans are sent at least 200 ms before their frame.

**Packing order**
- Priority by class: **confirm › track › cued › search**.
- Earliest deadline first inside a class.
- A guaranteed minimum share of every frame is kept for search (`search_min_share`).
- Deferred looks age, so nothing starves.

**Per-look budget**
- Each look costs `dwell + switch_guard`, where the switch guard is the beam-change time (about 100 µs).
- **Looks may span frames** (correction of 5 Nov 2026). A long-range dwell (for example 133 ms) runs into the next frame, and that frame's budget is reduced by the spill-over.

**Look compiler:** turns each look into `tx_az/el`, `rx[n]` offsets, a range gate and a waveform id.

## 4. Time (M4)

**Global time**
- GPS UTC runs continuously. No button starts, pauses or stops it.
- All times are **int64 µs UTC since the Unix epoch**.

**Experiment buttons**
- **Start** picks T0 on the 100 ms grid: Now, Next minute, or an explicit UTC time.
- **Pause** stops planning, but the frame count goes on and those frames are empty.
- **Resume** rejoins the same grid.
- **Stop** ends the experiment at `at_us` and freezes MET (MET = t − T0).

**Clock quality**
- The board is held to under 1 µs (GPS PPS); the host to under 1 ms (PTP / chrony).
- A clock watchdog moves the experiment to `FAULTED` when lock or offset is lost beyond the drift budget.

**Console clock:** the console shows backend time from `clock_sync {server_utc_us, t0_us, frame_k, gps_ok}` every 1 s. It never runs its own clock.

**Example**
- Start at 10:04:00.800 with "Next minute" gives T0 = 10:05:00.000.
- `FRAME_PLAN(0)` is sent at 10:04:59.800, and frame 0 executes at 10:05:00.000.

**Correction:** the EROS EPS of 0.2–2.0 s applies only to `startradar`, the one-off start trigger. It is not a per-frame delay. The board's own per-plan intake time is an open hardware question.

## 5. Experiment state machine

`CONFIG → PREPARED → INITIALIZED → ARMED → RUNNING ⇄ PAUSED → STOPPED`, plus `FAULTED` (from ARMED, RUNNING or PAUSED). Initialize loads waveforms and calibration.

## 6. ICD v3 (M5)

**Messages**

| Message | Purpose |
|---|---|
| `FRAME_PLAN` 0x11 | One frame per message (split into fragments if it exceeds the MTU), 10 per second |
| `FRAME_ACK` 0x08 | Keyed on `frame_id`; lists rejected looks |
| `LOOK_CANCEL` 0x12 | |
| `LOOK_EXECUTED` 0x13 | |
| `DETECTION` 0x0A | |
| `OP_MODE` 0x04 | START (t0_us), STOP (at_us), PAUSE, RESUME |
| `GPS_HEARTBEAT` 0x10 | 1 Hz |

**Gateway behaviour**
- One process owns the UDP socket. It uses sequence ids and deduplicates.
- No ACK after 30 ms → resend.
- Still no ACK by `t_frame − EPS` → NOT_SENT.
- 3 consecutive misses → FAULTED.

**Ownership:** the draft byte layout is in the loop's golden ICD tests. It becomes binding through an ADR at phase P05, and the hardware team must confirm it.

## 7. Tracker and closed loop (M9)

**Association and confirmation**
- Detections are correlated by `look_id`, then associated by GNN inside a gate.
- The filter is a TLE-aided EKF whose state is the deviation from the SGP4 orbit.
- A track is confirmed 2-of-3 and dropped after N misses. A missing report is not a miss.

**Revisit**
- Revisit is the longest interval that keeps the predicted angular σ ≤ 0.05 × beamwidth, clamped to 0.2–2 s.
- A lost track is re-cued.

**Reaction time:** a detection in frame K gives a follow-up look in frame K+3 at the earliest (about 300 ms).

## 8. Fallback ladder (risk review)

Each step keeps Tier 1 and Tier 2. Only the boundary with the board moves:
1. Full design (K+2).
2. K+3 / K+4 lead.
3. Host or GPU CFAR.
4. Preloaded per-pass look table plus REPLACE patches (open-loop TLE pointing plus a bias fit).
5. The System Controller's own radar scheduler runs patterns.

`lead_frames` and the execution mode are configuration from the start.

## 9. Open hardware and client questions (they can change the board boundary)

| ID | Question |
|---|---|
| B1 | Who does pulse-level scheduling: this scheduler or the System Controller? |
| B2/B3 | Does the board queue future-dated looks? How deep is the queue, and what is the minimum lead? |
| B10 | What is in a detection report: look_id, rx index, units, angle accuracy? Who runs the tracker? |
| C12 | What "20 simultaneous objects" means |
| Q-board | Digital channel count (8 RFSoCs, at most 128 channels); how many transmit beams can fire at once |
| Q-site | The radar's site coordinates, boresight and field of view (tests use a stated test site until answered) |
| Q-band | The radar's carrier frequency (Doppler tests use a stated value until answered) |
