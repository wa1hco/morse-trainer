# SPDX-License-Identifier: GPL-3.0-or-later
"""Scoring, levels, and the daily streak."""

from __future__ import annotations

from datetime import date

from morse_trainer.scoring.score import (
    latency_bonus_points,
    level_for_xp,
    level_title,
    points_for_answer,
    update_streak,
    xp_to_reach_level,
)


def test_correct_answer_pays_speed_and_quickness():
    points, combo = points_for_answer(True, 20, 0.4, 0)
    assert combo == 1
    assert points == 10 + 20 + 20


def test_combo_adds_and_misses_do_not_subtract():
    points, combo = points_for_answer(True, 20, 2.0, 1)
    assert combo == 2
    assert points == 10 + 20 + 0 + 1
    missed, cleared = points_for_answer(False, 20, 0.1, combo)
    assert missed == 0
    assert cleared == 0


def test_latency_bonus_ramps_from_instant_to_two_seconds():
    assert latency_bonus_points(None) == 0
    assert latency_bonus_points(-0.2) == 20
    assert latency_bonus_points(0.4) == 20
    assert latency_bonus_points(1.2) == 10
    assert latency_bonus_points(2.0) == 0
    assert latency_bonus_points(4.0) == 0


def test_combo_bonus_caps_at_twenty():
    points, combo = points_for_answer(True, 15, 2.0, 25)
    assert combo == 26
    assert points == 10 + 15 + 20


def test_level_curve():
    assert xp_to_reach_level(1) == 0
    assert xp_to_reach_level(2) == 150
    assert xp_to_reach_level(3) == 450
    assert xp_to_reach_level(4) == 900
    assert level_for_xp(0) == 1
    assert level_for_xp(149) == 1
    assert level_for_xp(150) == 2
    assert level_for_xp(449) == 2
    assert level_for_xp(450) == 3
    assert level_title(1) == "Listener"
    assert level_title(4) == "Contester"


def test_streak_counts_consecutive_days_once():
    today = date(2026, 11, 28)
    streak, last = update_streak(None, today, 0, qualifies=True)
    assert (streak, last) == (1, "2026-11-28")
    streak, last = update_streak(last, today, streak, qualifies=True)
    assert streak == 1
    next_day = date(2026, 11, 29)
    streak, last = update_streak(last, next_day, streak, qualifies=True)
    assert (streak, last) == (2, "2026-11-29")
    later = date(2026, 12, 2)
    streak, last = update_streak(last, later, streak, qualifies=True)
    assert streak == 1
    kept, unchanged = update_streak(last, later, streak, qualifies=False)
    assert (kept, unchanged) == (1, last)
