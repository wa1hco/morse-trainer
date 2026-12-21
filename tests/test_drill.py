# SPDX-License-Identifier: GPL-3.0-or-later
"""Simulated drills: instant, groups, calls, and copy-behind."""

from __future__ import annotations

import random

from morse_trainer.drills.engine import DrillEngine, items_for, plan_copy_chunks
from morse_trainer.model import COPY_BEHIND, GROUPS, INSTANT, WORDS, Settings


def _settings(**overrides) -> Settings:
    settings = Settings(
        koch_unlocked=4,
        char_wpm=20,
        eff_wpm=12,
        session_size=10,
        copy_lag=2,
        group_length=5,
    )
    for key, value in overrides.items():
        setattr(settings, key, value)
    return settings


def test_instant_session_scores_correct_answers():
    engine = DrillEngine(INSTANT, _settings(session_size=4), rng=random.Random(1))
    prompt = engine.start()
    assert len(prompt.expected) == 1
    for _ in range(4):
        engine.arm_times([10.0], [10.5])
        event = engine.handle_character(engine.current.expected[0], 10.9)
        assert event.accepted
        assert event.correct
    assert event.session_complete
    summary = engine.summary()
    assert summary.answered == 4
    assert summary.correct == 4
    assert summary.score > 0
    assert summary.best_combo == 4


def test_instant_replay_does_not_grade():
    engine = DrillEngine(INSTANT, _settings(), rng=random.Random(2))
    engine.start()
    event = engine.handle_enter(1.0)
    assert event.replay
    assert engine.answered == 0


def test_groups_grade_on_the_fifth_character():
    engine = DrillEngine(GROUPS, _settings(session_size=10, group_length=5), rng=random.Random(3))
    engine.start()
    assert len(engine.current.expected) == 5
    engine.arm_times([0, 1, 2, 3, 4], [0.4, 1.4, 2.4, 3.4, 4.4])
    event = None
    for index, char in enumerate(engine.current.expected):
        event = engine.handle_character(char, 0.5 + index)
    assert event is not None and event.item_complete
    assert event.correct
    assert engine.answered == 5


def test_groups_default_to_two_characters():
    engine = DrillEngine(GROUPS, _settings(session_size=10, group_length=2), rng=random.Random(3))
    engine.start()
    assert len(engine.current.expected) == 2
    event = None
    for index, char in enumerate(engine.current.expected):
        event = engine.handle_character(char, 0.5 + index)
    assert event is not None and event.item_complete
    assert engine.answered == 2


def test_group_lengths_two_through_five_are_sent():
    for length in (2, 3, 4, 5):
        engine = DrillEngine(
            GROUPS, _settings(session_size=20, group_length=length), rng=random.Random(length)
        )
        prompt = engine.start()
        assert len(prompt.expected) == length
        assert engine.target_items == items_for(GROUPS, 20, length)
        assert engine.target_items * length >= 20
        assert engine.target_items >= 4


def test_items_for_groups_stays_near_the_session_size():
    assert items_for(GROUPS, 20, 2) == 10
    assert items_for(GROUPS, 20, 5) == 4
    assert items_for(GROUPS, 20, 3) >= 4
    assert items_for(INSTANT, 20) == 20


def test_groups_backspace_before_submit():
    engine = DrillEngine(GROUPS, _settings(), rng=random.Random(4))
    engine.start()
    engine.handle_character("K", 1.0)
    engine.handle_backspace()
    assert engine.buffer == ""
    assert engine.answered == 0


def test_word_mode_submits_on_enter():
    engine = DrillEngine(WORDS, _settings(koch_unlocked=41), rng=random.Random(5))
    prompt = engine.start()
    assert engine.using_real_words
    for char in prompt.expected:
        engine.handle_character(char, 1.0)
    event = engine.handle_enter(2.0)
    assert event.item_complete
    assert event.correct
    assert event.reveal == prompt.text


def test_limited_alphabet_falls_back_to_practice_groups():
    engine = DrillEngine(WORDS, _settings(koch_unlocked=2), rng=random.Random(6))
    prompt = engine.start()
    assert not engine.using_real_words
    assert set(prompt.text) <= set("KM")


def test_copy_behind_ignores_early_keys_then_scores():
    engine = DrillEngine(
        COPY_BEHIND,
        _settings(session_size=4, copy_lag=1),
        rng=random.Random(7),
    )
    prompt = engine.start()
    early = engine.handle_character(prompt.expected[0], 0.2)
    assert early.hold
    assert engine.answered == 0
    engine.note_started(0)
    still = engine.handle_character(prompt.expected[0], 0.3)
    assert still.hold
    engine.note_started(1)
    engine.arm_times([0.0, 0.5, 1.0, 1.5], [0.3, 0.8, 1.3, 1.8])
    event = engine.handle_character(prompt.expected[0], 0.55)
    assert event.accepted and event.correct
    assert not event.session_complete
    engine.note_stream_complete()
    for char in prompt.expected[1:]:
        event = engine.handle_character(char, 2.0)
    # session_size 4 is one short burst, so finishing it ends the session.
    assert event.session_complete
    assert engine.summary().correct == 4


def test_copy_behind_sends_short_bursts_across_a_session():
    chunks = plan_copy_chunks(20, random.Random(1))
    assert len(chunks) >= 3
    assert all(4 <= size <= 6 for size in chunks)
    assert sum(chunks) >= 20
    engine = DrillEngine(
        COPY_BEHIND,
        _settings(session_size=20, copy_lag=1),
        rng=random.Random(11),
    )
    prompt = engine.start()
    assert 4 <= len(prompt.expected) <= 6
    assert engine.target_items >= 3
    engine.note_stream_complete()
    event = None
    for char in prompt.expected:
        event = engine.handle_character(char, 2.0)
    assert event is not None
    assert event.item_complete
    assert not event.session_complete
    assert engine.running
    assert engine.current is not None
    assert 4 <= len(engine.current.expected) <= 6


def test_mastered_groups_session_steps_length_up():
    settings = _settings(session_size=20, group_length=2, auto_group_length=True, koch_unlocked=2)
    engine = DrillEngine(GROUPS, settings, rng=random.Random(9))
    engine.start()
    while engine.running and engine.current is not None:
        engine.arm_times([0.0] * 8, [0.2] * 8)
        for char in engine.current.expected:
            engine.handle_character(char, 0.4)
    summary = engine.summary()
    assert summary.answered >= 20
    assert summary.accuracy == 1
    assert summary.next_group_length == 3
    assert "3" in summary.group_message


def test_manual_group_length_does_not_step_when_auto_is_off():
    settings = _settings(session_size=20, group_length=2, auto_group_length=False, koch_unlocked=2)
    engine = DrillEngine(GROUPS, settings, rng=random.Random(9))
    engine.start()
    while engine.running and engine.current is not None:
        for char in engine.current.expected:
            engine.handle_character(char, 0.4)
    summary = engine.summary()
    assert summary.next_group_length is None
    assert summary.group_message == ""


def test_stop_keeps_partial_credit():
    engine = DrillEngine(INSTANT, _settings(session_size=8), rng=random.Random(8))
    engine.start()
    engine.arm_times([1.0], [1.4])
    engine.handle_character(engine.current.expected[0], 1.6)
    summary = engine.stop()
    assert summary.answered == 1
    assert summary.correct == 1
    assert not engine.running
