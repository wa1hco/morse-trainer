# SPDX-License-Identifier: GPL-3.0-or-later
"""Copy-behind accepts a key only once the tone is ahead by the lag."""

from __future__ import annotations

import pytest

from morse_trainer.drills.copy_behind import CopyBehindState


def _state(lag: int, started: int = 0, typed: str = "", done: bool = False) -> CopyBehindState:
    return CopyBehindState(
        sent=tuple("KMURSN"),
        lag=lag,
        started=started,
        typed=tuple(typed),
        stream_complete=done,
    )


def test_lag_must_be_at_least_one():
    with pytest.raises(ValueError):
        CopyBehindState(sent=tuple("KM"), lag=0)


def test_one_behind_opens_when_the_next_character_starts():
    state = _state(lag=1, started=1)
    assert not state.accepts_input()
    state = state.mark_started(1)
    assert state.started == 2
    assert state.accepts_input()
    state, accepted = state.push("k")
    assert accepted
    assert state.typed == ("K",)
    # Now hearing character index 1 (the second). Need character index 2
    # before the second key is legal: started > 1 + 1.
    assert not state.accepts_input()
    state = state.mark_started(2)
    assert state.accepts_input()


def test_two_behind_waits_for_the_third_character():
    state = _state(lag=2)
    state = state.mark_started(0).mark_started(1)
    assert state.started == 2
    assert not state.accepts_input()
    state = state.mark_started(2)
    assert state.accepts_input()
    state, accepted = state.push("K")
    assert accepted and not state.accepts_input()


def test_early_key_is_ignored():
    state = _state(lag=2, started=2)
    again, accepted = state.push("K")
    assert not accepted
    assert again.typed == ()


def test_stream_end_flushes_the_lag():
    state = _state(lag=2, started=6, typed="KMUR")
    assert not state.accepts_input()
    state = state.mark_complete()
    assert state.accepts_input()
    state, accepted = state.push("S")
    assert accepted
    state, accepted = state.push("N")
    assert accepted
    assert not state.accepts_input()
    assert "".join(state.typed) == "KMURSN"


def test_mark_started_does_not_move_backward():
    state = _state(lag=1, started=4)
    assert state.mark_started(1).started == 4
    assert state.mark_started(-1).started == 4
