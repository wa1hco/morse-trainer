# SPDX-License-Identifier: GPL-3.0-or-later
"""Choose the next character, leaning on what is still weak."""

from __future__ import annotations

import random
import statistics
from dataclasses import dataclass

# Characters that operators mix up at contest speed. A weakness in one
# member raises the weight of the others that are already in the lesson.
CONFUSABLE_GROUPS: tuple[tuple[str, ...], ...] = (
    ("E", "I", "S", "H", "5"),
    ("T", "M", "O", "0"),
    ("A", "N"),
    ("A", "W", "J", "1"),
    ("U", "V", "4"),
    ("D", "B", "6"),
    ("G", "Z", "7"),
    ("G", "Q"),
    ("Q", "Y", "C"),
    ("R", "L", "F"),
    ("P", "X"),
    ("K", "C"),
    (".", ","),
    ("?", "/"),
)

# Recent window shorter than this is treated as "still unknown".
MIN_SAMPLES = 3
# A correct answer slower than this maps to a full latency penalty.
LATENCY_FULL_SECONDS = 1.5
# error_rate at or above this counts as weak for the pair boost.
WEAK_ERROR_RATE = 0.40


@dataclass(frozen=True)
class CharMemory:
    """What the selector knows about one character."""

    recent: tuple[tuple[bool, float | None], ...] = ()
    confusions: int = 0


EMPTY_MEMORY = CharMemory()


def confusable_partners(char: str) -> frozenset[str]:
    partners: set[str] = set()
    for group in CONFUSABLE_GROUPS:
        if char in group:
            partners.update(group)
    partners.discard(char)
    return frozenset(partners)


def is_confusable_pair(expected: str, typed: str) -> bool:
    if not typed or expected == typed:
        return False
    return typed in confusable_partners(expected)


def _error_rate(memory: CharMemory) -> float:
    if len(memory.recent) < MIN_SAMPLES:
        return 0.45
    correct = sum(1 for ok, _latency in memory.recent if ok)
    return 1.0 - (correct / len(memory.recent))


def _latency_norm(memory: CharMemory) -> float:
    if len(memory.recent) < MIN_SAMPLES:
        return 0.45
    latencies = [lat for ok, lat in memory.recent if ok and lat is not None]
    if not latencies:
        return 0.0
    median = statistics.median(latencies)
    return max(0.0, min(1.0, float(median) / LATENCY_FULL_SECONDS))


def _is_weak(memory: CharMemory, error_rate: float) -> bool:
    if memory.confusions > 0:
        return True
    return len(memory.recent) >= MIN_SAMPLES and error_rate >= WEAK_ERROR_RATE


def base_weight(char: str, memory: CharMemory, newest: str | None) -> float:
    """Weight before the confusable-pair boost.

    ``1 + 4 * (0.65 * error + 0.35 * latency)``, then ×3 for the newest
    Koch character, then ×(1 + 0.25 per recent confusion, capped at +0.75).
    """
    error_rate = _error_rate(memory)
    latency_norm = _latency_norm(memory)
    weakness = 0.65 * error_rate + 0.35 * latency_norm
    weight = 1.0 + 4.0 * weakness
    if newest is not None and char == newest:
        weight *= 3.0
    if memory.confusions > 0:
        weight *= 1.0 + min(0.75, 0.25 * memory.confusions)
    return weight


def selection_weights(
    chars: list[str] | tuple[str, ...],
    memories: dict[str, CharMemory],
    newest: str | None,
) -> dict[str, float]:
    """Relative draw weights for the unlocked characters.

    After the base weight, any character whose confusable partner is weak
    is multiplied by 1.5 so look-alike pairs show up together.
    """
    if not chars:
        return {}
    rates: dict[str, float] = {}
    bases: dict[str, float] = {}
    for char in chars:
        memory = memories.get(char, EMPTY_MEMORY)
        rates[char] = _error_rate(memory)
        bases[char] = base_weight(char, memory, newest)
    weak = {
        char
        for char in chars
        if _is_weak(memories.get(char, EMPTY_MEMORY), rates[char])
    }
    weights: dict[str, float] = {}
    for char in chars:
        weight = bases[char]
        if confusable_partners(char) & weak:
            weight *= 1.5
        weights[char] = weight
    return weights


def select_character(
    rng: random.Random,
    chars: list[str] | tuple[str, ...],
    memories: dict[str, CharMemory],
    newest: str | None,
) -> str:
    if not chars:
        raise ValueError("no characters to choose from")
    weights = selection_weights(chars, memories, newest)
    population = list(chars)
    return rng.choices(population, weights=[weights[c] for c in population], k=1)[0]
