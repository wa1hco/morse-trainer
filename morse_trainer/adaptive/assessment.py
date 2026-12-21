# SPDX-License-Identifier: GPL-3.0-or-later
"""Staircase listening check and the plan it recommends."""

from __future__ import annotations

import random
from dataclasses import dataclass

from morse_trainer.morse.code import KOCH_ORDER

MAX_ROUNDS = 6
MIN_ROUNDS = 3
CHARS_PER_ROUND = 8
ADVANCE_ACCURACY = 0.875
DROP_ACCURACY = 0.625
GOOD_ROUND = 0.80


@dataclass(frozen=True)
class RoundResult:
    char_wpm: int
    eff_wpm: int
    expected: tuple[str, ...]
    typed: tuple[str, ...]

    @property
    def accuracy(self) -> float:
        if not self.expected:
            return 0.0
        correct = 0
        for index, char in enumerate(self.expected):
            if index < len(self.typed) and self.typed[index].upper() == char.upper():
                correct += 1
        return correct / len(self.expected)


@dataclass(frozen=True)
class Recommendation:
    unlocked_count: int
    char_wpm: int
    eff_wpm: int
    weak_chars: tuple[str, ...]
    track: str  # "beginner", "building", "contest"
    summary: str


def initial_speeds() -> tuple[int, int]:
    """Character speed, effective speed for round 1."""
    return 20, 10


def make_round_prompts(rng: random.Random, count: int = CHARS_PER_ROUND) -> list[str]:
    """Sample the whole Koch alphabet so weaknesses are visible."""
    return [rng.choice(KOCH_ORDER) for _ in range(count)]


def adjust_speed(char_wpm: int, eff_wpm: int, accuracy: float) -> tuple[int, int]:
    """Next round's speeds from this round's accuracy."""
    char_wpm = int(char_wpm)
    eff_wpm = min(int(eff_wpm), char_wpm)
    if accuracy >= ADVANCE_ACCURACY:
        if eff_wpm < char_wpm:
            eff_wpm = min(char_wpm, eff_wpm + 2)
        else:
            char_wpm = min(60, char_wpm + 2)
            eff_wpm = char_wpm
    elif accuracy < DROP_ACCURACY:
        if eff_wpm > 6:
            eff_wpm = max(6, eff_wpm - 2)
        elif char_wpm > 15:
            char_wpm = max(15, char_wpm - 2)
            eff_wpm = min(eff_wpm, char_wpm)
    return char_wpm, eff_wpm


def should_stop(rounds: list[RoundResult]) -> bool:
    if len(rounds) >= MAX_ROUNDS:
        return True
    if len(rounds) < MIN_ROUNDS:
        return False
    if rounds[-1].accuracy < DROP_ACCURACY and rounds[-2].accuracy < DROP_ACCURACY:
        return True
    last = rounds[-1]
    if last.char_wpm >= 40 and last.eff_wpm >= 40 and last.accuracy >= ADVANCE_ACCURACY:
        return True
    return False


def recommend(rounds: list[RoundResult]) -> Recommendation:
    """Turn finished rounds into a starting lesson and speed."""
    if not rounds:
        return Recommendation(
            unlocked_count=2,
            char_wpm=20,
            eff_wpm=8,
            weak_chars=(),
            track="beginner",
            summary=(
                "Start with K and M. A crisp 20 WPM character speed and wider "
                "spacing (8 WPM overall) is a good first step."
            ),
        )

    mean_accuracy = sum(item.accuracy for item in rounds) / len(rounds)
    attempts: dict[str, int] = {}
    correct: dict[str, int] = {}
    for item in rounds:
        for index, char in enumerate(item.expected):
            attempts[char] = attempts.get(char, 0) + 1
            got = item.typed[index] if index < len(item.typed) else ""
            if got.upper() == char.upper():
                correct[char] = correct.get(char, 0) + 1
            else:
                correct.setdefault(char, 0)
    weak = []
    for char, count in attempts.items():
        if correct[char] / count < GOOD_ROUND:
            weak.append(char)
    weak_sorted = tuple(char for char in KOCH_ORDER if char in set(weak))

    good = [item for item in rounds if item.accuracy >= GOOD_ROUND]
    if good:
        best = max(good, key=lambda item: (item.eff_wpm, item.char_wpm))
        plateau_char, plateau_eff = best.char_wpm, best.eff_wpm
    else:
        easiest = min(rounds, key=lambda item: (item.eff_wpm, item.char_wpm))
        plateau_char = easiest.char_wpm
        plateau_eff = max(8, min(easiest.eff_wpm, 12))

    weak_fraction = (len(weak_sorted) / len(attempts)) if attempts else 1.0

    if mean_accuracy < 0.50:
        return Recommendation(
            unlocked_count=2,
            char_wpm=20,
            eff_wpm=8,
            weak_chars=weak_sorted,
            track="beginner",
            summary=(
                "Start with K and M. A crisp 20 WPM character speed and wider "
                "spacing (8 WPM overall) is the right first step."
            ),
        )

    if mean_accuracy >= GOOD_ROUND and weak_fraction <= 0.30:
        weak_text = _weak_phrase(weak_sorted)
        return Recommendation(
            unlocked_count=len(KOCH_ORDER),
            char_wpm=plateau_char,
            eff_wpm=plateau_eff,
            weak_chars=weak_sorted,
            track="contest",
            summary=(
                f"You can take the full character set at {plateau_char} WPM characters, "
                f"{plateau_eff} WPM overall. {weak_text}"
            ),
        )

    if weak_sorted:
        unlocked = max(2, KOCH_ORDER.index(weak_sorted[0]) + 1)
    else:
        unlocked = len(KOCH_ORDER)
    newest = KOCH_ORDER[unlocked - 1]
    char_wpm = plateau_char if plateau_char >= 15 else 20
    char_wpm = max(18, char_wpm) if plateau_char >= 15 else 20
    eff_wpm = min(char_wpm, max(plateau_eff, 8))
    return Recommendation(
        unlocked_count=unlocked,
        char_wpm=char_wpm,
        eff_wpm=eff_wpm,
        weak_chars=weak_sorted,
        track="building",
        summary=(
            f"Open the lesson through {newest} and practice at "
            f"{char_wpm} WPM characters, {eff_wpm} WPM overall. "
            "The early misses set the pace."
        ),
    )


def _weak_phrase(weak: tuple[str, ...]) -> str:
    if not weak:
        return "Nothing stood out as a weak spot."
    shown = ", ".join(weak[:6])
    extra = f" and {len(weak) - 6} more" if len(weak) > 6 else ""
    return f"Extra time will go to {shown}{extra}."


class AssessmentRunner:
    """Step through the listening check. The page plays audio and feeds keys."""

    def __init__(self, rng: random.Random | None = None) -> None:
        self.rng = rng or random.Random()
        self.rounds: list[RoundResult] = []
        self.char_wpm, self.eff_wpm = initial_speeds()
        self.expected: list[str] = []
        self.typed: list[str] = []
        self.index = 0
        self.phase = "ready"  # ready, running, between, done

    def begin_round(self) -> list[str]:
        self.expected = make_round_prompts(self.rng)
        self.typed = []
        self.index = 0
        self.phase = "running"
        return list(self.expected)

    def current_char(self) -> str | None:
        if self.phase != "running" or self.index >= len(self.expected):
            return None
        return self.expected[self.index]

    def answer(self, char: str) -> bool:
        """Record one answer. True when the round (and maybe the check) is over."""
        if self.phase != "running":
            return False
        self.typed.append(char.upper())
        self.index += 1
        if self.index < len(self.expected):
            return False
        result = RoundResult(
            self.char_wpm,
            self.eff_wpm,
            tuple(self.expected),
            tuple(self.typed),
        )
        self.rounds.append(result)
        if should_stop(self.rounds):
            self.phase = "done"
            return True
        self.char_wpm, self.eff_wpm = adjust_speed(self.char_wpm, self.eff_wpm, result.accuracy)
        self.phase = "between"
        return True

    def recommendation(self) -> Recommendation:
        return recommend(self.rounds)
