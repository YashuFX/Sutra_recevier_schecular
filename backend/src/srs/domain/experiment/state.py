"""The experiment state machine as a transition table (ARCHITECTURE section 2, GT C-05).

States: CONFIG -> PREPARED -> INITIALIZED -> ARMED -> RUNNING <-> PAUSED -> STOPPED, and FAULTED
from ARMED, RUNNING or PAUSED. STOPPED and FAULTED are terminal. `transition` is pure: it returns
the event record and never does I/O (the use case in P07 persists it, RULES A6).

Command set (P00 PHASE-CHECK N2, ASSUMPTION: the names are ours, the pairs are the golden's):
PREPARE, INITIALIZE, ARM, START, PAUSE, RESUME, STOP, FAULT. "8 x 8 pairs" in C-05 means every
(state, command) pair: 8 states x 8 commands = 64, of which 11 are legal. The clock watchdog that
issues FAULT is P08, not here.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from types import MappingProxyType

from srs.domain.errors import DomainError


class ExperimentState(StrEnum):
    """Where an experiment is in its life."""

    CONFIG = "CONFIG"
    PREPARED = "PREPARED"
    INITIALIZED = "INITIALIZED"
    ARMED = "ARMED"
    RUNNING = "RUNNING"
    PAUSED = "PAUSED"
    STOPPED = "STOPPED"
    FAULTED = "FAULTED"


class Command(StrEnum):
    """What an operator or the watchdog asks for. Declaration order is the sort order."""

    PREPARE = "PREPARE"
    INITIALIZE = "INITIALIZE"
    ARM = "ARM"
    START = "START"
    PAUSE = "PAUSE"
    RESUME = "RESUME"
    STOP = "STOP"
    FAULT = "FAULT"


_S = ExperimentState
_C = Command

# The only legal (state, command) -> next state pairs. Any other pair is illegal (API 409).
TRANSITIONS: MappingProxyType[tuple[ExperimentState, Command], ExperimentState] = MappingProxyType(
    {
        (_S.CONFIG, _C.PREPARE): _S.PREPARED,
        (_S.PREPARED, _C.INITIALIZE): _S.INITIALIZED,
        (_S.INITIALIZED, _C.ARM): _S.ARMED,
        (_S.ARMED, _C.START): _S.RUNNING,
        (_S.RUNNING, _C.PAUSE): _S.PAUSED,
        (_S.PAUSED, _C.RESUME): _S.RUNNING,
        (_S.RUNNING, _C.STOP): _S.STOPPED,
        (_S.PAUSED, _C.STOP): _S.STOPPED,
        (_S.ARMED, _C.FAULT): _S.FAULTED,
        (_S.RUNNING, _C.FAULT): _S.FAULTED,
        (_S.PAUSED, _C.FAULT): _S.FAULTED,
    }
)

TERMINAL_STATES = frozenset({_S.STOPPED, _S.FAULTED})


def allowed_commands(state: ExperimentState) -> tuple[Command, ...]:
    """The commands legal in `state`, in `Command` declaration order (deterministic)."""
    return tuple(command for command in Command if (state, command) in TRANSITIONS)


class IllegalTransition(DomainError):  # noqa: N818 -- the name is fixed by GT C-05
    """`command` is not legal in `state` (API 409 `ILLEGAL_TRANSITION`)."""

    code = "ILLEGAL_TRANSITION"

    def __init__(self, state: ExperimentState, command: Command) -> None:
        self.state = state
        self.command = command
        self.allowed = allowed_commands(state)
        allowed = ", ".join(self.allowed) or "none (terminal state)"
        super().__init__(f"{command.value} is illegal in {state.value}; allowed: {allowed}")


@dataclass(frozen=True, slots=True)
class TransitionEvent:
    """The record of one state change; the caller persists it (no I/O here)."""

    command: Command
    from_state: ExperimentState
    to_state: ExperimentState
    at_us: int


def transition(state: ExperimentState, command: Command, at_us: int) -> TransitionEvent:
    """Apply `command` to `state` at `at_us`; raise `IllegalTransition` for an illegal pair."""
    to_state = TRANSITIONS.get((state, command))
    if to_state is None:
        raise IllegalTransition(state, command)
    return TransitionEvent(command=command, from_state=state, to_state=to_state, at_us=at_us)
