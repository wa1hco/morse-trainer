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


def test_early_key_is_queued_once_the_character_has_started():
    state = _state(lag=2, started=2)
    assert not state.accepts_input()
    assert state.can_queue()
    state, queued = state.queue("K", 1.0)
    assert queued
    assert state.typed == ()
    assert state.pending == (("K", 1.0),)
    # Character index 1 has also started, so the next key can wait too.
    assert state.can_queue()
    state, queued = state.queue("M", 1.1)
    assert queued
    assert not state.can_queue()
    state = state.mark_started(2)
    state, committed = state.drain()
    assert committed == (("K", 1.0),)
    assert state.typed == ("K",)
    assert state.pending == (("M", 1.1),)


def test_key_before_the_character_starts_is_rejected():
    state = _state(lag=1, started=0)
    assert not state.can_queue()
    again, queued = state.queue("K", 0.1)
    assert not queued
    assert again.pending == ()
    again, accepted = state.push("K")
    assert not accepted
    assert again.typed == ()


def test_fast_keys_stay_in_order_until_the_lag_catches_up():
    state = _state(lag=1, started=2)
    state, accepted = state.push("K")
    assert accepted
    state, queued = state.queue("M", 1.2)
    assert queued
    state, queued = state.queue("U", 1.3)
    assert not queued
    state = state.mark_started(2)
    state, committed = state.drain()
    assert [char for char, _when in committed] == ["M"]
    assert state.typed == ("K", "M")
    assert state.pending == ()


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


def test_stream_end_releases_held_keys():
    state = _state(lag=1, started=4, typed="KMU")
    state, queued = state.queue("R", 2.0)
    assert queued
    assert not state.accepts_input()
    state = state.mark_complete()
    state, committed = state.drain()
    assert committed == (("R", 2.0),)
    assert "".join(state.typed) == "KMUR"


def test_mark_started_does_not_move_backward():
    state = _state(lag=1, started=4)
    assert state.mark_started(1).started == 4
    assert state.mark_started(-1).started == 4
