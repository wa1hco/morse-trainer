# SPDX-License-Identifier: GPL-3.0-or-later
"""Listening-check staircase and the plan it recommends."""

from __future__ import annotations

from morse_trainer.adaptive.assessment import (
    AssessmentRunner,
    RoundResult,
    adjust_speed,
    recommend,
    should_stop,
)
from morse_trainer.morse.code import KOCH_ORDER


def _round(expected: str, typed: str, char_wpm: int = 20, eff_wpm: int = 10) -> RoundResult:
    return RoundResult(char_wpm, eff_wpm, tuple(expected), tuple(typed))


def test_speed_steps_up_and_down():
    assert adjust_speed(20, 10, 1.0) == (20, 12)
    assert adjust_speed(20, 20, 1.0) == (22, 22)
    assert adjust_speed(20, 10, 0.5) == (20, 8)
    assert adjust_speed(20, 12, 0.75) == (20, 12)
    assert adjust_speed(20, 6, 0.2) == (18, 6)


def test_stop_rules():
    easy = [_round("KMURS", "KMURS") for _ in range(2)]
    assert not should_stop(easy)
    hard = [_round("KMURS", "XXXXX"), _round("KMURS", "YYYYY"), _round("KMURS", "ZZZZZ")]
    assert should_stop(hard)
    finished = [_round("KM", "KM") for _ in range(6)]
    assert should_stop(finished)
    fast = [_round("KMURS", "KMURS", 40, 40) for _ in range(3)]
    assert should_stop(fast)


def test_beginner_recommendation():
    rounds = [_round("KMRSUAPT", "XXXXXXXX") for _ in range(3)]
    plan = recommend(rounds)
    assert plan.track == "beginner"
    assert plan.unlocked_count == 2
    assert plan.char_wpm == 20
    assert plan.eff_wpm == 8


def test_contest_recommendation_when_copy_is_solid():
    rounds = [
        _round("KMRSUAPT", "KMRSUAPT", 22, 18),
        _round("LWI.NJEF", "LWI.NJEF", 22, 18),
        _round("0Y,VG5/Q", "0Y,VG5/Q", 22, 18),
    ]
    plan = recommend(rounds)
    assert plan.track == "contest"
    assert plan.unlocked_count == len(KOCH_ORDER)
    assert plan.char_wpm == 22
    assert plan.eff_wpm == 18


def test_building_recommendation_stops_at_the_first_weak_character():
    # K and M are clean. R, the third Koch character, is missed.
    rounds = [
        _round("KKMMRRKK", "KKMMKKKK", 20, 14),
        _round("MMKKRRMM", "MMKKMMMM", 20, 14),
        _round("KKMMRRKK", "KKMMKKKK", 20, 14),
    ]
    plan = recommend(rounds)
    assert plan.track == "building"
    assert plan.unlocked_count == KOCH_ORDER.index("R") + 1
    assert "R" in plan.weak_chars
    assert plan.eff_wpm <= plan.char_wpm


def test_runner_finishes_and_recommends():
    runner = AssessmentRunner()
    runner.begin_round()
    finished = False
    while runner.phase != "done":
        if runner.phase == "between":
            runner.begin_round()
        char = runner.current_char()
        assert char is not None
        finished = runner.answer("X")
    assert finished
    assert runner.phase == "done"
    plan = runner.recommendation()
    assert plan.track == "beginner"
    assert plan.unlocked_count == 2
