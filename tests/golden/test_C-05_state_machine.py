"""C-05: the state machine. Every (state, command) pair, 8 x 8 = 64, is legal or IllegalTransition.

Golden source: loop_dev_plan/golden_tests/GT_CORE.md (C-05): "legal: CONFIG -> PREPARED ->
INITIALIZED -> ARMED -> RUNNING <-> PAUSED -> STOPPED; FAULTED from ARMED, RUNNING, PAUSED; every
other pair raises IllegalTransition (API 409). STOPPED and FAULTED are terminal."
The 8 commands are pinned in P00 PHASE-CHECK N2 (ASSUMPTION): the legal pairs below are written
out by hand here, so the test does not read its expectation from the table under test.
"""

from __future__ import annotations

import itertools

import pytest

from srs.domain.experiment.state import (
    Command,
    ExperimentState,
    IllegalTransition,
    TransitionEvent,
    allowed_commands,
    transition,
)

pytestmark = pytest.mark.gate("C-05")

S = ExperimentState
C = Command
AT_US = 1_793_873_100_000_000

LEGAL: dict[tuple[ExperimentState, Command], ExperimentState] = {
    (S.CONFIG, C.PREPARE): S.PREPARED,
    (S.PREPARED, C.INITIALIZE): S.INITIALIZED,
    (S.INITIALIZED, C.ARM): S.ARMED,
    (S.ARMED, C.START): S.RUNNING,
    (S.RUNNING, C.PAUSE): S.PAUSED,
    (S.PAUSED, C.RESUME): S.RUNNING,
    (S.RUNNING, C.STOP): S.STOPPED,
    (S.PAUSED, C.STOP): S.STOPPED,
    (S.ARMED, C.FAULT): S.FAULTED,
    (S.RUNNING, C.FAULT): S.FAULTED,
    (S.PAUSED, C.FAULT): S.FAULTED,
}
ALL_PAIRS = list(itertools.product(S, C))
TERMINAL = (S.STOPPED, S.FAULTED)


def test_there_are_8_states_and_8_commands() -> None:
    assert len(ExperimentState) == len(Command) == 8
    assert len(ALL_PAIRS) == 64


@pytest.mark.parametrize(("state", "command"), ALL_PAIRS, ids=lambda member: member.value)
def test_every_pair_is_legal_or_raises_illegal_transition(
    state: ExperimentState, command: Command
) -> None:
    expected = LEGAL.get((state, command))
    if expected is None:
        with pytest.raises(IllegalTransition) as refused:
            transition(state, command, AT_US)
        assert refused.value.state is state
        assert refused.value.command is command
        assert refused.value.allowed == allowed_commands(state)
    else:
        event = transition(state, command, AT_US)
        assert event == TransitionEvent(
            command=command, from_state=state, to_state=expected, at_us=AT_US
        )


@pytest.mark.parametrize("state", TERMINAL)
def test_terminal_states_allow_no_command(state: ExperimentState) -> None:
    assert allowed_commands(state) == ()
    for command in Command:
        with pytest.raises(IllegalTransition):
            transition(state, command, AT_US)


def test_fault_is_reachable_only_from_armed_running_paused() -> None:
    sources = {state for state in ExperimentState if (state, C.FAULT) in LEGAL}
    assert sources == {S.ARMED, S.RUNNING, S.PAUSED}
    for state in ExperimentState:
        if state in sources:
            assert transition(state, C.FAULT, AT_US).to_state is S.FAULTED
        else:
            with pytest.raises(IllegalTransition):
                transition(state, C.FAULT, AT_US)


def test_the_happy_path_walks_from_config_to_stopped() -> None:
    state = S.CONFIG
    path = (C.PREPARE, C.INITIALIZE, C.ARM, C.START, C.PAUSE, C.RESUME, C.PAUSE, C.STOP)
    visited = [state]
    for command in path:
        state = transition(state, command, AT_US).to_state
        visited.append(state)
    assert visited == [
        S.CONFIG,
        S.PREPARED,
        S.INITIALIZED,
        S.ARMED,
        S.RUNNING,
        S.PAUSED,
        S.RUNNING,
        S.PAUSED,
        S.STOPPED,
    ]
