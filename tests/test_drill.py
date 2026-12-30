# SPDX-License-Identifier: GPL-3.0-or-later
"""Simulated drills: instant, groups, calls, and copy-behind."""

from __future__ import annotations

import random

from morse_trainer.adaptive.selector import CharMemory
from morse_trainer.drills.engine import DrillEngine, items_for, plan_copy_chunks
from morse_trainer.morse.code import KOCH_ORDER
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
    assert summary.xp == summary.score
    assert summary.best_combo == 4
    assert summary.progress_headline() == "4 of 4"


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
        assert engine.target_items == 20
        assert engine.target_items == items_for(GROUPS, 20, length)
        assert engine.item_label == "Group 1 of 20"
        assert engine.progress_count == "0 / 20"


def test_items_for_counts_groups_and_callsigns():
    for length in (2, 3, 4, 5):
        assert items_for(GROUPS, 20, length) == 20
    assert items_for(GROUPS, 12, 5) == 12
    assert items_for(WORDS, 20) == 20
    assert items_for(WORDS, 10) == 10
    assert items_for(INSTANT, 20) == 20
    assert items_for(COPY_BEHIND, 20) == len(plan_copy_chunks(20))
    bursts = plan_copy_chunks(20)
    assert sum(bursts) >= 20
    assert all(4 <= size <= 6 for size in bursts)
    assert len(bursts) < 20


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
    held = engine.handle_character(prompt.expected[0], 0.3)
    assert held.buffered
    assert engine.answered == 0
    assert engine.copy_pending == prompt.expected[0]
    released = engine.note_started(1)
    assert released and released[0].accepted and released[0].correct
    assert engine.answered == 1
    engine.arm_times([0.0, 0.5, 1.0, 1.5], [0.3, 0.8, 1.3, 1.8])
    engine.note_stream_complete()
    event = None
    for char in prompt.expected[1:]:
        event = engine.handle_character(char, 2.0)
    # session_size 4 is one short burst, so finishing it ends the session.
    assert event is not None and event.session_complete
    assert engine.summary().correct == 4


def test_copy_behind_lag1_fast_keys_are_held_not_dropped():
    engine = DrillEngine(
        COPY_BEHIND,
        _settings(session_size=4, copy_lag=1),
        rng=random.Random(7),
    )
    prompt = engine.start()
    engine.note_started(0)
    engine.note_started(1)
    first = engine.handle_character(prompt.expected[0], 0.4)
    assert first.accepted and first.correct
    # Second character has started, but lag 1 still wants the third.
    second = engine.handle_character(prompt.expected[1], 0.41)
    assert second.buffered
    assert engine.answered == 1
    released = engine.note_started(2)
    assert released and released[-1].accepted
    assert engine.copy_typed == "".join(prompt.expected[:2])
    assert engine.answered == 2
    engine.note_started(3)
    third = engine.handle_character(prompt.expected[2], 0.8)
    assert third.accepted
    last = engine.handle_character(prompt.expected[3], 0.81)
    assert last.buffered
    finished = engine.note_stream_complete()
    assert finished and finished[-1].session_complete
    assert engine.summary().correct == 4


def test_copy_behind_lag2_fast_burst_stays_aligned():
    engine = DrillEngine(
        COPY_BEHIND,
        _settings(session_size=4, copy_lag=2),
        rng=random.Random(7),
    )
    prompt = engine.start()
    engine.note_started(0)
    engine.note_started(1)
    held = engine.handle_character(prompt.expected[0], 0.3)
    assert held.buffered
    engine.note_started(2)
    assert engine.copy_typed == prompt.expected[0]
    # Type the next two as soon as they have been heard.
    engine.note_started(3)
    second = engine.handle_character(prompt.expected[1], 0.6)
    assert second.accepted
    third = engine.handle_character(prompt.expected[2], 0.61)
    assert third.buffered
    fourth = engine.handle_character(prompt.expected[3], 0.62)
    assert fourth.buffered
    finished = engine.note_stream_complete()
    assert finished and finished[-1].session_complete
    assert engine.summary().correct == len(prompt.expected)
    assert engine.summary().answered == len(prompt.expected)


def test_copy_behind_heard_times_accept_a_key_before_the_poll():
    engine = DrillEngine(
        COPY_BEHIND,
        _settings(session_size=4, copy_lag=1),
        rng=random.Random(7),
    )
    prompt = engine.start()
    engine.arm_times([0.0, 0.5, 1.0, 1.5], [0.3, 0.8, 1.3, 1.8])
    # The UI has not yet processed char_start, but character 1 has been heard.
    event = engine.handle_character(prompt.expected[0], 0.55)
    assert event.accepted and event.correct
    assert engine.answered == 1
    # The next key is still inside character 1, so lag 1 holds it.
    held = engine.handle_character(prompt.expected[1], 0.56)
    assert held.buffered
    assert engine.answered == 1
    # Character 2 has now been heard, even though char_start has not been delivered.
    released = engine.handle_character(prompt.expected[2], 1.05)
    assert engine.copy_typed == "".join(prompt.expected[:2])
    assert released.buffered
    assert engine.copy_pending == prompt.expected[2]


def test_copy_behind_burst_boundary_does_not_steal_or_drop_keys():
    engine = DrillEngine(
        COPY_BEHIND,
        _settings(session_size=20, copy_lag=1),
        rng=random.Random(11),
    )
    prompt = engine.start()
    engine.note_stream_complete()
    event = None
    for char in prompt.expected:
        event = engine.handle_character(char, 2.0)
    assert event is not None and event.item_complete
    assert not event.session_complete
    answered = engine.answered
    engine.pause_input()
    nxt = engine.current
    assert nxt is not None
    stray = engine.handle_character(nxt.expected[0], 2.1)
    assert stray.hold
    assert engine.answered == answered
    engine.resume_input()
    engine.note_started(0)
    held = engine.handle_character(nxt.expected[0], 2.2)
    assert held.buffered
    engine.note_started(1)
    assert engine.copy_typed == nxt.expected[0]
    assert engine.answered == answered + 1


def test_copy_behind_last_character_held_until_burst_ends():
    engine = DrillEngine(
        COPY_BEHIND,
        _settings(session_size=4, copy_lag=1),
        rng=random.Random(3),
    )
    prompt = engine.start()
    for index in range(len(prompt.expected)):
        engine.note_started(index)
    for char in prompt.expected[:-1]:
        event = engine.handle_character(char, 1.0)
        assert event.accepted
    last = engine.handle_character(prompt.expected[-1], 1.1)
    assert last.buffered
    assert engine.running
    finished = engine.note_stream_complete()
    assert finished and finished[-1].item_complete
    assert engine.summary().correct == len(prompt.expected)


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
    summary = _play_perfect(DrillEngine(GROUPS, settings, rng=random.Random(9)))
    assert summary.items_answered == 20
    assert summary.items_correct == 20
    assert summary.answered == 40
    assert summary.accuracy == 1
    assert summary.next_group_length == 3
    assert "3" in summary.group_message
    assert summary.progress_headline() == "20 of 20 groups"
    assert summary.decision.kind == "koch"
    assert summary.decision.unlocked_count == 3
    assert summary.decision.char_wpm == settings.char_wpm
    assert summary.decision.eff_wpm == settings.eff_wpm
    assert summary.score > 0
    assert summary.xp == summary.score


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


def _play_perfect(engine: DrillEngine):
    engine.start()
    while engine.running and engine.current is not None:
        expected = engine.current.expected
        engine.arm_times([0.0] * len(expected), [0.2] * len(expected))
        event = None
        for index, char in enumerate(expected):
            event = engine.handle_character(char, 0.4)
            if engine.mode == GROUPS and event is not None and not event.session_complete:
                if engine.answered >= 20 and engine.item_index < engine.target_items:
                    assert engine.running
        if engine.mode == WORDS and event is not None and not event.item_complete:
            event = engine.handle_enter(0.5)
        assert event is not None and event.item_complete
    return engine.summary()


def test_instant_session_still_ends_after_its_characters():
    engine = DrillEngine(INSTANT, _settings(session_size=20), rng=random.Random(1))
    engine.start()
    assert engine.target_items == 20
    assert engine.progress_count == "0 / 0"
    event = None
    for _ in range(19):
        event = engine.handle_character(engine.current.expected[0], 1.0)
        assert event is not None and not event.session_complete
    assert engine.progress_count == "19 / 19"
    event = engine.handle_character(engine.current.expected[0], 1.0)
    assert event.session_complete
    summary = engine.summary()
    assert summary.answered == 20
    assert summary.progress_headline() == "20 of 20"


def test_groups_run_for_twenty_groups_at_every_length():
    scores = {}
    for length in (2, 3, 4, 5):
        settings = _settings(
            session_size=20,
            group_length=length,
            auto_group_length=True,
            koch_unlocked=2,
        )
        engine = DrillEngine(GROUPS, settings, rng=random.Random(length))
        engine.start()
        assert engine.item_label == "Group 1 of 20"
        seen_past_twenty_characters = False
        while engine.running and engine.current is not None:
            assert len(engine.current.expected) == length
            before = engine.answered
            for char in engine.current.expected:
                event = engine.handle_character(char, 0.4)
            assert event.item_complete
            assert engine.answered == before + length
            if engine.answered >= 20 and engine.item_index < 20:
                seen_past_twenty_characters = True
                assert engine.running
                assert not event.session_complete
                assert engine.progress_count == f"{engine.item_index} / 20"
                assert "char" not in engine.item_label.lower()
        assert seen_past_twenty_characters
        assert event.session_complete
        summary = engine.summary()
        assert summary.items_answered == 20
        assert summary.items_correct == 20
        assert summary.answered == 20 * length
        assert summary.correct == 20 * length
        assert summary.accuracy == 1
        assert summary.target_items == 20
        assert summary.progress_headline() == "20 of 20 groups"
        assert summary.score > 0
        assert summary.xp == summary.score
        assert summary.decision.kind == "koch"
        assert summary.decision.unlocked_count == 3
        if length < 5:
            assert summary.next_group_length == length + 1
        else:
            assert summary.next_group_length is None
        scores[length] = summary.score
    assert scores[5] > scores[4] > scores[3] > scores[2]


def test_shorter_groups_session_still_counts_groups():
    settings = _settings(session_size=12, group_length=3, koch_unlocked=2)
    summary = _play_perfect(DrillEngine(GROUPS, settings, rng=random.Random(12)))
    assert summary.items_answered == 12
    assert summary.answered == 36
    assert summary.progress_headline() == "12 of 12 groups"


def test_group_accuracy_stays_per_character():
    """A few missed groups can still master on character accuracy.

    17 of 20 groups is 85%. The same session is 37 of 40 characters, 92.5%.
    Group length steps from the character figure.
    """
    engine = DrillEngine(
        GROUPS,
        _settings(session_size=20, group_length=2, auto_group_length=True, koch_unlocked=2),
        rng=random.Random(4),
    )
    engine.start()
    for _ in range(3):
        expected = engine.current.expected
        wrong = "M" if expected[0] != "M" else "K"
        engine.arm_times([0.0, 0.0], [0.2, 0.2])
        engine.handle_character(wrong, 0.4)
        engine.handle_character(expected[1], 0.4)
    assert engine.items_correct == 0
    assert engine.item_index == 3
    assert engine.correct_n == 3
    assert engine.answered == 6
    assert engine.progress_count == "3 / 20"
    while engine.running and engine.current is not None:
        engine.arm_times([0.0, 0.0], [0.2, 0.2])
        for char in engine.current.expected:
            engine.handle_character(char, 0.4)
    summary = engine.summary()
    assert summary.items_answered == 20
    assert summary.items_correct == 17
    assert summary.answered == 40
    assert summary.correct == 37
    assert summary.accuracy == 37 / 40
    assert summary.progress_headline() == "17 of 20 groups"
    assert summary.next_group_length == 3
    assert summary.score > 0
    assert "short" not in summary.decision.message.lower()


def test_callsigns_run_for_twenty_calls():
    settings = _settings(session_size=20, koch_unlocked=len(KOCH_ORDER))
    engine = DrillEngine(WORDS, settings, rng=random.Random(3))
    engine.start()
    assert engine.target_items == 20
    assert engine.item_label == "Call 1 of 20"
    assert engine.using_real_words
    characters = 0
    calls = 0
    continued_past_twenty_characters = False
    while engine.running and engine.current is not None:
        expected = engine.current.expected
        assert len(expected) >= 2
        engine.arm_times([0.0] * len(expected), [0.2] * len(expected))
        for char in expected:
            event = engine.handle_character(char, 0.4)
        assert event is not None and not event.item_complete
        event = engine.handle_enter(0.5)
        calls += 1
        characters += len(expected)
        assert event.item_complete
        assert engine.item_index == calls
        if characters >= 20 and calls < 20:
            continued_past_twenty_characters = True
            assert engine.running
            assert not event.session_complete
            assert engine.progress_count == f"{calls} / 20"
    assert continued_past_twenty_characters
    assert calls == 20
    summary = engine.summary()
    assert summary.items_answered == 20
    assert summary.items_correct == 20
    assert summary.answered == characters
    assert summary.answered > 20
    assert summary.accuracy == 1
    assert summary.progress_headline() == "20 of 20 calls"
    assert summary.decision.kind == "speed_up"
    assert summary.decision.eff_wpm == settings.eff_wpm + 1
    assert summary.decision.char_wpm == settings.char_wpm
    assert summary.score > 0
    assert summary.xp == summary.score
    assert summary.next_group_length is None


def test_early_callsign_lesson_still_sends_twenty_practice_groups():
    settings = _settings(session_size=20, koch_unlocked=2, auto_group_length=True)
    engine = DrillEngine(WORDS, settings, rng=random.Random(6))
    summary = _play_perfect(engine)
    assert summary.items_answered == 20
    assert summary.answered == 80
    assert summary.accuracy == 1
    assert summary.progress_headline() == "20 of 20 calls"
    assert summary.decision.kind == "koch"
    assert summary.decision.unlocked_count == 3
    assert summary.next_group_length is None


def test_stopped_groups_session_reports_groups_finished():
    engine = DrillEngine(GROUPS, _settings(session_size=20, group_length=4), rng=random.Random(8))
    engine.start()
    for _ in range(3):
        for char in engine.current.expected:
            engine.handle_character(char, 0.4)
    engine.handle_character(engine.current.expected[0], 0.4)
    summary = engine.stop()
    assert summary.items_answered == 4
    assert summary.items_correct == 3
    assert summary.answered == 16
    assert summary.correct == 13
    assert summary.target_items == 20
    assert summary.progress_headline() == "3 of 4 groups · 4 of 20 groups"
    assert summary.next_group_length is None


def _play_perfect_mode(engine: DrillEngine):
    engine.start()
    while engine.running and engine.current is not None:
        expected = engine.current.expected
        engine.arm_times([0.0] * len(expected), [0.2] * len(expected))
        if engine.mode == COPY_BEHIND:
            engine.note_stream_complete()
        event = None
        for char in expected:
            event = engine.handle_character(char, 0.4)
        if engine.mode == WORDS and event is not None and not event.item_complete:
            event = engine.handle_enter(0.5)
        assert event is not None and event.item_complete
    return engine.summary()


def test_newest_character_gets_practice_at_every_koch_stage():
    modes = (INSTANT, GROUPS, WORDS, COPY_BEHIND)
    for unlocked in (2, 10, 19, 35, 40):
        for mode in modes:
            copies = []
            for seed in range(12):
                settings = _settings(
                    koch_unlocked=unlocked,
                    session_size=20,
                    group_length=2,
                    auto_group_length=False,
                )
                engine = DrillEngine(mode, settings, rng=random.Random(seed + unlocked))
                newest = engine.newest
                summary = _play_perfect_mode(engine)
                heard = sum(1 for attempt in summary.attempts if attempt.char == newest)
                copies.append(heard)
                assert heard >= 5, (mode, unlocked, seed, heard)
                if unlocked >= 10 and mode == INSTANT:
                    assert heard <= 10
                if mode in (GROUPS, WORDS):
                    assert summary.items_answered == 20
                    assert summary.target_items == 20
                assert summary.decision.char_wpm == settings.char_wpm
            assert min(copies) >= 5


def test_perfect_sessions_unlock_the_next_character_across_the_course():
    modes = (INSTANT, GROUPS, WORDS, COPY_BEHIND)
    for unlocked in (2, 10, 19, 35, 40):
        for mode in modes:
            settings = _settings(
                koch_unlocked=unlocked,
                session_size=20,
                group_length=2,
                auto_group_length=False,
            )
            engine = DrillEngine(mode, settings, rng=random.Random(unlocked * 10 + len(mode)))
            summary = _play_perfect_mode(engine)
            assert summary.accuracy == 1
            assert summary.decision.kind == "koch", (mode, unlocked, summary.decision.message)
            assert summary.decision.unlocked_count == unlocked + 1
            assert summary.decision.char_wpm == settings.char_wpm
            assert summary.decision.eff_wpm == settings.eff_wpm
            if mode in (GROUPS, WORDS):
                assert summary.items_answered == 20


def test_weak_newest_character_holds_a_large_lesson():
    settings = _settings(koch_unlocked=19, session_size=20, auto_group_length=False)
    engine = DrillEngine(INSTANT, settings, rng=random.Random(19))
    engine.start()
    newest = engine.newest
    missed_newest = 0
    while engine.running and engine.current is not None:
        expected = engine.current.expected[0]
        typed = expected
        if expected == newest and missed_newest < 2:
            typed = "K" if newest != "K" else "M"
            missed_newest += 1
        engine.handle_character(typed, 0.4)
    summary = engine.summary()
    newest_attempts = [attempt for attempt in summary.attempts if attempt.char == newest]
    newest_hits = sum(1 for attempt in newest_attempts if attempt.correct)
    assert newest_attempts
    assert newest_hits / len(newest_attempts) < 0.80
    assert summary.decision.kind == "hold"
    assert summary.decision.unlocked_count == 19
    assert summary.decision.char_wpm == settings.char_wpm


def test_recent_newest_mastery_unlocks_when_this_session_is_thin():
    newest = KOCH_ORDER[18]
    memories = {newest: CharMemory(tuple((True, 0.3) for _ in range(8)), 0)}
    settings = _settings(koch_unlocked=19, session_size=20)
    engine = DrillEngine(INSTANT, settings, memories=memories, rng=random.Random(2))
    assert engine._newest_prior.attempts == 8
    assert engine._newest_prior.correct == 8
    summary = _play_perfect_mode(engine)
    assert summary.decision.kind == "koch"
    assert summary.decision.unlocked_count == 20
