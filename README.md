# Sutra_recevier_schecular

The Sutra radar scheduler, rebuilt as a clean two-tier system:

- **Tier 1, mission planner (every 5 s):** turns TLE passes into tasks, then scores and admits them within the beam and transmit-time budgets. It never talks to hardware.
- **Tier 2, frame scheduler (every 100 ms, on GPS time):** packs looks for frame k+2, compiles them into `FRAME_PLAN` messages and sends them through the hardware gateway. It closes the loop on `LOOK_EXECUTED` and `DETECTION` reports, with a tracker and adaptive revisit.

| Item | Location |
|---|---|
| Design inputs (read-only) | [`docs/reference/`](docs/reference/) |
| Decisions | [`docs/adr/`](docs/adr/) |

The code is built phase by phase in a gated development loop. Every phase has golden tests, an independent review and an architecture re-look before it merges into `main`. The loop's working files stay local and are not in this repository.

## Status

Set-up only. Phase P00 (foundation: tooling, Docker, health, gate) starts once the tech stack in [ADR 0001](docs/adr/0001-tech-stack.md) is approved.
