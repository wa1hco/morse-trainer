# SPDX-License-Identifier: GPL-3.0-or-later
"""Session points, experience, and the daily streak."""

from __future__ import annotations

from datetime import date, timedelta

# XP required to reach a level: 150 * (level - 1) * level / 2.
# Level 1 is 0, level 2 is 150, level 3 is 450, level 4 is 900.


def points_for_answer(
    correct: bool,
    char_wpm: int,
    latency_s: float | None,
    combo_before: int,
) -> tuple[int, int]:
    """Points for one character, and the combo after this answer.

    Misses score 0 and clear the combo. They never subtract.
    A correct character is 10, plus the character speed, plus up to 20
    for a quick answer, plus 1 for each step of the current combo
    (capped at +20). An answer with no timing measurement gets no
    quickness points. An answer before the tone finished counts as instant.
    """
    if not correct:
        return 0, 0
    combo = max(0, int(combo_before)) + 1
    speed_bonus = max(0, int(round(char_wpm)))
    latency_bonus = latency_bonus_points(latency_s)
    combo_bonus = min(max(combo - 1, 0), 20)
    return 10 + speed_bonus + latency_bonus + combo_bonus, combo


def latency_bonus_points(latency_s: float | None) -> int:
    if latency_s is None:
        return 0
    latency_s = max(0.0, float(latency_s))
    if latency_s <= 0.4:
        return 20
    if latency_s >= 2.0:
        return 0
    return int(round(20.0 * (2.0 - latency_s) / 1.6))


def xp_to_reach_level(level: int) -> int:
    """Total XP required to arrive at ``level`` (level 1 needs 0)."""
    if level <= 1:
        return 0
    return 150 * (level - 1) * level // 2


def level_for_xp(xp: int) -> int:
    if xp <= 0:
        return 1
    level = 1
    while xp_to_reach_level(level + 1) <= xp:
        level += 1
        if level > 500:
            break
    return level


def xp_progress(xp: int) -> tuple[int, int, int]:
    """Level, XP into this level, and XP needed to finish the level."""
    level = level_for_xp(xp)
    start = xp_to_reach_level(level)
    end = xp_to_reach_level(level + 1)
    return level, xp - start, end - start


def level_title(level: int) -> str:
    title = "Listener"
    for minimum, name in (
        (1, "Listener"),
        (2, "Student"),
        (3, "Operator"),
        (4, "Contester"),
        (5, "Sprinter"),
        (7, "Traffic handler"),
        (9, "High speed"),
        (12, "QRQ"),
    ):
        if level >= minimum:
            title = name
    return title


def update_streak(
    last_iso: str | None,
    today: date,
    streak: int,
    qualifies: bool,
) -> tuple[int, str | None]:
    """Advance the daily streak.

    A day counts once the operator answers at least 10 characters.
    The same day does not add another day. A gap starts the streak over at 1.
    """
    if not qualifies:
        return streak, last_iso
    last = date.fromisoformat(last_iso) if last_iso else None
    if last == today:
        return max(streak, 1), today.isoformat()
    if last is not None and last == today - timedelta(days=1):
        return streak + 1, today.isoformat()
    return 1, today.isoformat()


def qualifies_for_streak(answered: int) -> bool:
    return answered >= 10
