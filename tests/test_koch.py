# SPDX-License-Identifier: GPL-3.0-or-later
"""Koch order and when a session adds a character or changes speed."""

from __future__ import annotations

from morse_trainer.adaptive.progression import (
    MIN_ANSWERS,
    CharSample,
    SessionSnapshot,
    evaluate_progress,
    next_group_length,
)
from morse_trainer.morse.code import KOCH_ORDER, MORSE, lesson_label, unlocked_alphabet


def test_koch_order_starts_with_k_m_and_covers_the_course():
    assert KOCH_ORDER[:2] == "KM"
    assert len(KOCH_ORDER) == len(set(KOCH_ORDER)) == 41
    assert set("ABCDEFGHIJKLMNOPQRSTUVWXYZ") <= set(KOCH_ORDER)
    assert set("0123456789") <= set(KOCH_ORDER)
    assert set(".,?/= ") - {" "} <= set(KOCH_ORDER)
    for char in KOCH_ORDER:
        assert char in MORSE
    assert unlocked_alphabet(2) == "KM"
    assert "M" in lesson_label(2)
    assert "Full set" in lesson_label(len(KOCH_ORDER))


def _snap(
    *,
    answered: int = 20,
    correct: int = 20,
    unlocked: int = 2,
    per_char: dict[str, tuple[int, int]] | None = None,
    latency: float | None = 0.4,
    char_wpm: int = 20,
    eff_wpm: int = 12,
) -> SessionSnapshot:
    newest = KOCH_ORDER[unlocked - 1]
    samples = {char: CharSample(attempts, hits) for char, (attempts, hits) in (per_char or {}).items()}
    if per_char is None:
        samples = {
            "K": CharSample(10, 10),
            newest: CharSample(10, 10),
        }
    return SessionSnapshot(
        answered=answered,
        correct=correct,
        per_char=samples,
        newest=newest,
        median_correct_latency=latency,
        unlocked_count=unlocked,
        char_wpm=char_wpm,
        eff_wpm=eff_wpm,
    )


def test_short_session_does_not_move_the_lesson():
    decision = evaluate_progress(_snap(answered=MIN_ANSWERS - 1, correct=MIN_ANSWERS - 1))
    assert decision.kind == "hold"
    assert decision.unlocked_count == 2
    assert decision.unlocked_char is None


def test_solid_session_adds_the_next_character_without_changing_speed():
    decision = evaluate_progress(_snap())
    assert decision.kind == "koch"
    assert decision.unlocked_char == "R"
    assert decision.unlocked_count == 3
    assert decision.char_wpm == 20
    assert decision.eff_wpm == 12


def test_milestone_session_adds_the_next_character_instead_of_raising_speed():
    # Four characters already in, and the session is quick: still unlock.
    decision = evaluate_progress(_snap(unlocked=4, per_char={"K": (8, 8), "S": (8, 8)}))
    assert decision.kind == "koch"
    assert decision.unlocked_char == "U"
    assert decision.unlocked_count == 5
    assert decision.eff_wpm == 12
    assert decision.char_wpm == 20


def test_passing_sessions_never_loop_on_speed_at_a_milestone():
    unlocked = 4
    char_wpm = 20
    eff_wpm = 12
    for _ in range(12):
        newest = KOCH_ORDER[unlocked - 1]
        decision = evaluate_progress(
            _snap(
                unlocked=unlocked,
                char_wpm=char_wpm,
                eff_wpm=eff_wpm,
                per_char={"K": (8, 8), newest: (8, 8)},
            )
        )
        assert decision.kind == "koch"
        assert decision.unlocked_count == unlocked + 1
        assert decision.char_wpm == 20
        assert decision.eff_wpm == 12
        unlocked = decision.unlocked_count
        char_wpm = decision.char_wpm
        eff_wpm = decision.eff_wpm
    assert unlocked == 16
    assert char_wpm == 20


def test_accurate_but_not_quick_milestone_still_adds_a_character():
    decision = evaluate_progress(
        _snap(unlocked=4, correct=18, answered=20, latency=0.4, per_char={"K": (8, 8), "S": (8, 8)})
    )
    # 90% clears Koch, 92% is the speed bar, so the new character still joins.
    assert decision.kind == "koch"
    assert decision.unlocked_count == 5


def test_missing_latency_does_not_count_as_quick():
    decision = evaluate_progress(_snap(unlocked=4, latency=None, per_char={"K": (8, 8), "S": (8, 8)}))
    assert decision.kind == "koch"


def test_newest_character_needs_enough_clean_copies():
    decision = evaluate_progress(_snap(per_char={"K": (15, 15), "M": (4, 4)}))
    assert decision.kind == "hold"
    assert decision.unlocked_count == 2
    assert "M" in decision.message


def _snap_with_prior(snap: SessionSnapshot, prior: tuple[int, int] | None) -> SessionSnapshot:
    newest_prior = None if prior is None else CharSample(prior[0], prior[1])
    return SessionSnapshot(
        answered=snap.answered,
        correct=snap.correct,
        per_char=snap.per_char,
        newest=snap.newest,
        median_correct_latency=snap.median_correct_latency,
        unlocked_count=snap.unlocked_count,
        char_wpm=snap.char_wpm,
        eff_wpm=snap.eff_wpm,
        newest_prior=newest_prior,
    )


def test_large_lesson_unlocks_when_newest_is_solid_in_a_short_sample():
    # 19 characters unlocked, Instant-sized session, newest heard twice and clean,
    # but recent practice already showed mastery.
    newest = KOCH_ORDER[18]
    snap = _snap_with_prior(
        _snap(
            unlocked=19,
            per_char={"K": (10, 10), newest: (2, 2)},
        ),
        (8, 8),
    )
    decision = evaluate_progress(snap)
    assert decision.kind == "koch"
    assert decision.unlocked_count == 20
    assert decision.unlocked_char == KOCH_ORDER[19]
    assert decision.char_wpm == 20
    assert decision.eff_wpm == 12


def test_recent_mastery_unlocks_even_if_newest_was_skipped_this_session():
    newest = KOCH_ORDER[34]
    snap = _snap_with_prior(
        _snap(unlocked=35, per_char={"K": (20, 20)}),
        (6, 6),
    )
    assert snap.newest == newest
    decision = evaluate_progress(snap)
    assert decision.kind == "koch"
    assert decision.unlocked_count == 36
    assert decision.char_wpm == 20


def test_weak_newest_still_holds_despite_earlier_mastery():
    newest = KOCH_ORDER[18]
    snap = _snap_with_prior(
        _snap(unlocked=19, per_char={"K": (16, 16), newest: (4, 2)}),
        (10, 10),
    )
    decision = evaluate_progress(snap)
    assert decision.kind == "hold"
    assert decision.unlocked_count == 19
    assert newest in decision.message


def test_five_clean_newest_copies_unlock_at_every_course_stage():
    for unlocked in (2, 10, 19, 35, 40):
        newest = KOCH_ORDER[unlocked - 1]
        decision = evaluate_progress(
            _snap(unlocked=unlocked, per_char={"K": (15, 15), newest: (5, 5)})
        )
        assert decision.kind == "koch", unlocked
        assert decision.unlocked_count == unlocked + 1
        assert decision.char_wpm == 20
        assert decision.eff_wpm == 12


def test_thin_newest_sample_without_history_still_holds():
    newest = KOCH_ORDER[18]
    decision = evaluate_progress(_snap(unlocked=19, per_char={"K": (18, 18), newest: (2, 2)}))
    assert decision.kind == "hold"
    assert decision.unlocked_count == 19


def test_shaky_character_blocks_the_new_one():
    decision = evaluate_progress(_snap(per_char={"K": (6, 3), "M": (14, 14)}))
    assert decision.kind == "hold"
    assert "shaky" in decision.message


def test_full_set_raises_effective_speed():
    decision = evaluate_progress(
        _snap(unlocked=len(KOCH_ORDER), per_char={KOCH_ORDER[-1]: (10, 10)})
    )
    assert decision.kind == "speed_up"
    assert decision.eff_wpm == 13
    assert decision.char_wpm == 20
    assert decision.unlocked_count == len(KOCH_ORDER)


def test_matched_speeds_never_raise_character_speed():
    decision = evaluate_progress(
        _snap(unlocked=len(KOCH_ORDER), char_wpm=20, eff_wpm=20, per_char={KOCH_ORDER[-1]: (10, 10)})
    )
    assert decision.char_wpm == 20
    assert decision.eff_wpm == 20
    assert decision.kind == "ceiling"
    assert "Character speed stays" in decision.message


def test_auto_speed_never_changes_character_speed_across_sessions():
    char_wpm = 18
    eff_wpm = 10
    for _ in range(20):
        decision = evaluate_progress(
            _snap(
                unlocked=len(KOCH_ORDER),
                char_wpm=char_wpm,
                eff_wpm=eff_wpm,
                per_char={KOCH_ORDER[-1]: (10, 10)},
            ),
            ceiling=40,
        )
        assert decision.char_wpm == 18
        assert decision.eff_wpm <= 18
        char_wpm = decision.char_wpm
        eff_wpm = decision.eff_wpm
    assert char_wpm == 18
    assert eff_wpm == 18


def test_auto_speed_stops_at_character_speed_even_below_the_ceiling():
    decision = evaluate_progress(
        _snap(
            unlocked=len(KOCH_ORDER),
            char_wpm=20,
            eff_wpm=20,
            per_char={KOCH_ORDER[-1]: (10, 10)},
        ),
        ceiling=40,
    )
    assert decision.kind == "ceiling"
    assert decision.char_wpm == 20
    assert decision.eff_wpm == 20


def test_auto_speed_stops_at_the_ceiling():
    decision = evaluate_progress(
        _snap(
            unlocked=len(KOCH_ORDER),
            char_wpm=40,
            eff_wpm=40,
            per_char={KOCH_ORDER[-1]: (10, 10)},
        ),
        ceiling=40,
    )
    assert decision.kind == "ceiling"
    assert decision.char_wpm == 40


def test_rough_session_eases_spacing_only():
    decision = evaluate_progress(_snap(answered=20, correct=8))
    assert decision.kind == "ease"
    assert decision.eff_wpm == 11
    assert decision.char_wpm == 20
    assert decision.unlocked_count == 2


def test_spacing_does_not_fall_through_the_floor():
    decision = evaluate_progress(_snap(answered=20, correct=4, eff_wpm=6))
    assert decision.kind == "hold"
    assert decision.eff_wpm == 6


def test_manual_lessons_still_raise_speed():
    decision = evaluate_progress(_snap(), auto_koch=False)
    assert decision.kind == "speed_up"
    assert decision.unlocked_count == 2
    assert decision.eff_wpm == 13


def test_characters_are_never_taken_away():
    decision = evaluate_progress(_snap(answered=20, correct=0, unlocked=10))
    assert decision.unlocked_count == 10


def test_spacing_does_not_block_a_later_unlock():
    hold = evaluate_progress(
        _snap(unlocked=4, per_char={"K": (16, 16), "S": (4, 4)}, latency=0.4)
    )
    assert hold.kind == "hold"
    assert hold.unlocked_count == 4
    assert hold.char_wpm == 20
    ready = evaluate_progress(_snap(unlocked=4, per_char={"K": (8, 8), "S": (8, 8)}))
    assert ready.kind == "koch"
    assert ready.unlocked_count == 5
    assert ready.char_wpm == 20


def test_group_length_steps_up_after_a_mastered_groups_session():
    length, message = next_group_length(
        2, mode="groups", auto=True, answered=20, accuracy=0.95, threshold=0.90
    )
    assert length == 3
    assert "3" in message
    length, _message = next_group_length(
        5, mode="groups", auto=True, answered=20, accuracy=1.0, threshold=0.90
    )
    assert length == 5


def test_group_length_manual_override_stays_when_auto_is_off():
    length, message = next_group_length(
        2, mode="groups", auto=False, answered=20, accuracy=1.0, threshold=0.90
    )
    assert length == 2
    assert message == ""
    length, _message = next_group_length(
        4, mode="instant", auto=True, answered=20, accuracy=1.0, threshold=0.90
    )
    assert length == 4
