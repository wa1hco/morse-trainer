# SPDX-License-Identifier: GPL-3.0-or-later
"""Adaptive weights lean on errors, slow answers, and confusable pairs."""

from __future__ import annotations

import random

import pytest

from morse_trainer.adaptive.selector import (
    CharMemory,
    base_weight,
    is_confusable_pair,
    newest_copy_target,
    select_character,
    selection_weights,
    spread_newest_slots,
)


def _memory(flags: list[bool], latency: float | None = 0.3, confusions: int = 0) -> CharMemory:
    return CharMemory(tuple((flag, latency if flag else None) for flag in flags), confusions)


def test_weight_formula_for_a_clean_character():
    # 10 correct at 0.3 s: error 0, latency 0.3/1.5 = 0.2, weakness 0.07, weight 1.28.
    memory = _memory([True] * 10, latency=0.3)
    assert base_weight("K", memory, newest=None) == 1.0 + 4.0 * (0.35 * 0.2)


def test_misses_outweigh_a_clean_character():
    weak = base_weight("H", _memory([False] * 10), newest=None)
    strong = base_weight("K", _memory([True] * 10, latency=0.3), newest=None)
    assert weak > strong * 2


def test_newest_character_is_tripled():
    memory = _memory([True] * 10, latency=0.3)
    assert base_weight("R", memory, newest="R") == 3 * base_weight("R", memory, newest=None)


def test_confusions_multiply_weight_and_cap():
    memory = _memory([True] * 10, latency=0.3, confusions=2)
    plain = base_weight("S", _memory([True] * 10, latency=0.3), newest=None)
    assert base_weight("S", memory, newest=None) == plain * 1.5
    heavy = _memory([True] * 10, latency=0.3, confusions=10)
    assert base_weight("S", heavy, newest=None) == plain * 1.75


def test_unknown_character_is_neither_ignored_nor_dominant():
    weight = base_weight("M", CharMemory(), newest=None)
    # Fewer than 3 samples uses error 0.45 and latency 0.45.
    assert weight == pytest.approx(1.0 + 4.0 * 0.45)


def test_weak_character_boosts_its_confusable_partner():
    chars = ["S", "H", "K"]
    memories = {
        "S": _memory([False] * 8),
        "H": _memory([True] * 8, latency=0.2),
        "K": _memory([True] * 8, latency=0.2),
    }
    weights = selection_weights(chars, memories, newest=None)
    # H is confusable with S, K is not. Same base, H gets the pair boost.
    assert weights["H"] == weights["K"] * 1.5
    assert weights["S"] > weights["K"]
    assert is_confusable_pair("S", "H")
    assert not is_confusable_pair("S", "K")


def test_selection_prefers_the_weaker_character():
    chars = ["K", "S"]
    memories = {
        "K": _memory([True] * 12, latency=0.2),
        "S": _memory([False] * 12),
    }
    rng = random.Random(0)
    draws = [select_character(rng, chars, memories, newest=None) for _ in range(2000)]
    assert draws.count("S") > draws.count("K")


def test_newest_copy_target_scales_with_session_length():
    assert newest_copy_target(20) == 5
    assert newest_copy_target(40) == 5
    assert newest_copy_target(10) == 2
    assert newest_copy_target(4) == 2
    assert newest_copy_target(0) == 0


def test_reserved_newest_slots_spread_across_the_session():
    slots = spread_newest_slots(random.Random(3), 20, 5)
    assert len(slots) == 5
    assert min(slots) < 8
    assert max(slots) >= 12
    assert spread_newest_slots(random.Random(1), 20, 0) == frozenset()
